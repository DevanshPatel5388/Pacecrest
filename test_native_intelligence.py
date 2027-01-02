"""Phase 3 native bridge contract, real local document fixtures, adversarial scope tests."""
import io
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from services import commands, discovery, document_search as doc, intents, native_search


def pack(members):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def pdf_bytes():
    # Minimal real searchable one-page PDF using the existing pypdf dependency.
    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
    w = PdfWriter()
    page = w.add_blank_page(width=300, height=300)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"):
        DictionaryObject({NameObject("/F1"): w._add_object(font)})})
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 20 100 Td (glacier needle) Tj ET")
    page[NameObject("/Contents")] = w._add_object(stream)
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


class Fixtures(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=Path.home() if sys.platform=="win32" else None)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve() / "Granted O'Brien"
        self.root.mkdir()

    def write(self, name, data):
        p = self.root/name
        p.write_bytes(data)
        return p

    def test_real_pdf_and_office_formats(self):
        data = {
            ".docx": pack({"word/document.xml": '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:r><w:t>glacier </w:t></w:r><w:r><w:t>needle</w:t></w:r></w:p></w:document>'}),
            ".pptx": pack({"ppt/slides/slide1.xml": '<a:p xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:t>glacier needle</a:t></a:p>'}),
            ".xlsx": pack({"xl/sharedStrings.xml": '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>glacier needle</t></si></sst>', "xl/worksheets/sheet1.xml": '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row><c t="s"><v>0</v></c></row></sheetData></worksheet>'}),
            ".odt": pack({"content.xml": '<text:p xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">glacier needle</text:p>'}),
            ".ods": pack({"content.xml": '<text:p xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">glacier needle</text:p>'}),
            ".odp": pack({"content.xml": '<text:p xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">glacier needle</text:p>'}),
            ".pdf": pdf_bytes(),
        }
        for suffix, raw in data.items():
            with self.subTest(suffix=suffix):
                self.assertEqual(doc.matches(raw,suffix,"glacier needle",timeout=3), (True, False))
                self.assertEqual(doc.matches(raw,suffix,"unrelated name",timeout=3), (False, False))
        self.write("report.pdf", data[".pdf"])
        self.write("unrelated.pdf", b"malformed")
        command = intents.parse("find PDF about glacier needle")
        self.assertEqual(command.criteria.content,"glacier needle")
        result = commands.search(command,[self.root])
        self.assertEqual([x.path.name for x in result.matches],["report.pdf"])
        self.assertTrue(result.content_limited)
        self.assertFalse(result.complete)

    def test_malformed_and_oversize(self):
        raw = pack({"word/document.xml": b'<!DOCTYPE x [<!ENTITY e "needle">]><x>&e;</x>'})
        self.assertEqual(doc.matches(raw,".docx","needle",timeout=3),(False,True))
        utf16 = pack({"word/document.xml": '<!DOCTYPE x><x>needle</x>'.encode("utf-16")})
        self.assertEqual(doc.matches(utf16,".docx","needle",timeout=3),(False,True))
        bomb = pack({"word/document.xml": b"x"*(doc.MAX_XML+1)})
        self.assertEqual(doc.matches(bomb,".docx","needle",timeout=3),(False,True))
        many = pack({str(i):b"" for i in range(doc.MAX_MEMBERS+1)})
        self.assertEqual(doc.matches(many,".docx","needle",timeout=3),(False,True))
        self.assertEqual(doc.matches(b"X"*(doc.MAX_FILE+1),".pdf","needle"),(False,True))
        self.assertEqual(doc.matches(b"broken",".pdf","needle",cancelled=lambda: True),(False,True))
        self.assertEqual(doc.matches(pdf_bytes(),".pdf","needle",timeout=.0001),(False,True))

    def test_query_escaping_and_restricted_catalog(self):
        cmd=intents.Intent("find","weird_% ' OR", "file", criteria=intents.Criteria(extensions=(".pdf",)))
        query=native_search.query_for([self.root],cmd)
        self.assertIn("SystemIndex WHERE (SCOPE='file:",query)
        self.assertIn("O''Brien",query)
        self.assertIn("System.FileExtension='.pdf'",query)
        self.assertIn("LIKE '%weird%'",query)
        self.assertNotIn("weird_%",query)
        self.assertIsNone(native_search.query_for([],cmd))
        self.assertIsNone(native_search.query_for([self.root.anchor],cmd))
        with patch.object(native_search,"system_powershell",return_value=None):
            self.assertIsNone(native_search.request(native_search.INDEX_SCRIPT,"query"))
        self.assertIsNone(native_search.request("arbitrary script"))

    def test_index_untrusted_rows_and_incomplete_search(self):
        safe=self.write("Glacier.pdf",b"good")
        outside=self.root.parent/"Glacier.pdf"
        outside.write_bytes(b"outside")
        bad=self.write("Glacier.exe",b"no")
        alias=self.root/"Glacier link.pdf"
        try:
            alias.symlink_to(outside)
        except OSError:
            alias=outside
        cmd=intents.parse("find glacier")
        hits=(str(safe),str(outside),str(bad),str(alias),str(safe))
        # Simulate Windows catalog while keeping host path validation semantics.
        with patch.object(commands.sys,"platform","win32"), patch.object(commands,"local_drive",side_effect=lambda p:p.is_absolute() and ".." not in p.parts), patch.object(native_search,"candidates",return_value=hits):
            result=commands.search(cmd,[self.root],limit=0)
        self.assertEqual([m.path for m in result.matches],[safe])
        self.assertEqual(result.matches[0].source,"index")
        self.assertFalse(result.complete)
        self.assertIsNone(result.exact)
        self.assertEqual(result.index_status,"supplemented")

    def test_native_failure_and_cancel_fall_back_without_false_completeness(self):
        self.write("Glacier.pdf", b"")
        cmd = intents.parse("find glacier")
        with patch.object(commands.sys,"platform","win32"), patch.object(commands,"local_drive",side_effect=lambda p:p.is_absolute()), patch.object(native_search,"candidates",return_value=None):
            result = commands.search(cmd,[self.root],limit=0)
        self.assertEqual(result.index_status,"unavailable")
        self.assertFalse(result.complete)
        self.assertIsNone(result.exact)
        with patch.object(native_search,"candidates") as query:
            commands.search(cmd,[self.root],cancelled=lambda: True)
            query.assert_not_called()

    def test_fixed_native_transport_and_timeout(self):
        import subprocess
        from unittest.mock import Mock
        child=Mock()
        child.communicate.return_value=(b'["safe"]',None)
        child.returncode=0
        child.poll.return_value=0
        with patch.object(native_search,"system_powershell",return_value=Path("/system/powershell.exe")), patch.object(native_search.subprocess,"Popen",return_value=child) as launch:
            self.assertEqual(native_search.request(native_search.INDEX_SCRIPT,"SQL 'literal'"),["safe"])
            args=launch.call_args.args[0]
            self.assertNotIn("SQL 'literal'",args)
            self.assertFalse(launch.call_args.kwargs["shell"])
            self.assertEqual(child.communicate.call_args.args[0],b"SQL 'literal'")
        child=Mock()
        child.poll.return_value=None
        child.communicate.side_effect=[subprocess.TimeoutExpired("fixed",.001), (b"",None)]
        with patch.object(native_search,"system_powershell",return_value=Path("/system/powershell.exe")), patch.object(native_search.subprocess,"Popen",return_value=child), patch.object(native_search.time,"monotonic",side_effect=[0,0,.5]):
            self.assertIsNone(native_search.request(native_search.INDEX_SCRIPT,"query",timeout=.1))
            child.kill.assert_called_once()

    def test_scope_before_target_probe_and_hardlinks(self):
        outside=self.root.parent/"outside.txt"
        outside.touch()
        original=commands.checked
        calls=[]
        def observe(p):
            calls.append(Path(p)); return original(p)
        with patch.object(commands,"checked",side_effect=observe):
            self.assertIsNone(commands.allowed(outside,[self.root]))
        self.assertNotIn(outside,calls)
        hard=self.root/"hard.txt"
        try:
            os.link(outside,hard)
        except OSError:
            self.skipTest("hard links unavailable")
        self.assertIsNone(commands.allowed(hard,[self.root]))

    def test_recency_breaks_relevance_ties(self):
        a=self.write("Budget alpha.pdf",b"")
        b=self.write("Budget beta.pdf",b"")
        os.utime(a,(1000000000,1000000000))
        os.utime(b,(1000000001,1000000001))
        result=commands.search(intents.parse("find budget PDF"),[self.root])
        self.assertEqual([m.path for m in result.matches],[b,a])

    def test_app_sources_strict_no_args_or_shortcuts(self):
        from services.window_layout import Desk
        self.assertEqual(discovery.icon_executable(r'"C:\Program Files\Example\App.exe",0'),r"C:\Program Files\Example\App.exe")
        for raw in (r"C:\Program Files\App.exe --flag",r"cmd.exe /c test",r"C:\test.lnk",r"@C:\test.dll,-2",r'"C:\app.exe" -run'):
            self.assertIsNone(discovery.icon_executable(raw))
        good=discovery.packaged("Example","Example.Product_123456789abcd!App")
        self.assertIsNotNone(good)
        self.assertIsNone(discovery.packaged("Example","Example.Product_123456789abcd!App /args"))
        self.assertIsNone(discovery.packaged("Windows Terminal","Microsoft.WindowsTerminal_123456789abcd!App"))
        with patch.object(discovery.sys,"platform","win32"),patch.object(native_search,"start_apps",return_value=()):
            self.assertFalse(discovery.launch(good))
        with patch.object(discovery.sys,"platform","win32"),patch.object(native_search,"start_apps",return_value=((good.name,good.app_id),)),patch.object(Desk,"launch") as launch:
            self.assertTrue(discovery.launch(good))
            self.assertEqual(launch.call_args.args[0].target,"app:"+good.app_id)

    @unittest.skipUnless(sys.platform=="win32","Native Windows only")
    def test_native_catalog_and_start_apps_smoke(self):
        # Availability is not guaranteed (service/index/enterprise policy).
        cmd=intents.parse("find files")
        rows=native_search.candidates([self.root],cmd)
        if rows is None:
            self.skipTest("Local Windows Search provider unavailable")
        self.assertIsInstance(rows,tuple)
        self.assertTrue(all(type(x) is str for x in rows))
        self.assertIsInstance(native_search.start_apps(),tuple)


if __name__=="__main__":
    unittest.main()
