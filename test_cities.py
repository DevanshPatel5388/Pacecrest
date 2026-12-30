"""Finding a city, also with a wrong spelling."""
import os
import unittest
from unittest.mock import patch
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from pacecrest import Pacecrest, style
from services.cities import Cities, City, apart, fold
from ui.physics import clock


class CitiesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cities = Cities()

    def first(self, text):
        found = self.cities.search(text)
        return f"{found[0].name}, {found[0].where}" if found else ""

    def test_right_spelling(self):
        for text, city in (("tor", "Toronto, Ontario, Canada"), ("london", "London, England, United Kingdom"),
                           ("London, Canada", "London, Ontario, Canada"), ("london ontario", "London, Ontario, Canada"),
                           ("montreal", "Montr\u00e9al, Quebec, Canada"), ("  NEW york ", "New York City, New York, United States")):
            self.assertEqual(self.first(text), city, text)

    def test_wrong_spelling_and_other_names(self):
        for text, city in (("Tornto", "Toronto"), ("Ahemdabad", "Ahmedabad"), ("Vankuver", "Vancouver"),
                           ("Missisauga", "Mississauga"), ("Kalgary", "Calgary"), ("Philidelphia", "Philadelphia"),
                           ("Istambul", "Istanbul"), ("Bombay", "Mumbai"), ("Bangalor", "Bengaluru"),
                           ("\u0aae\u0ac1\u0a82\u0aac\u0a88", "Mumbai"), ("\u041c\u043e\u0441\u043a\u0432\u0430", "Moscow")):
            self.assertEqual(self.first(text).split(",")[0], city, text)

    def test_nothing_sensible(self):
        for text in ("", "a", "   ", "xzqwv", ",", "%%", "1234567"):
            self.assertEqual(self.cities.search(text), [], text)

    def test_parts(self):
        self.assertEqual((fold("S\u00e3o  Paulo"), fold("Xi\u2019an"), fold("\u0141\u00f3d\u017a")), ("sao paulo", "xian", "lodz"))
        self.assertEqual([apart(*pair, 3) for pair in (("tornto", "toronto"), ("ahem", "ahmedabad"), ("par", "paris"))], [1, 1, 0])
        self.assertEqual(apart("abcdef", "uvwxyz", 2), 3)

    def test_memory_is_given_back(self):
        cities = Cities()
        self.assertTrue(cities.search("Paris"))
        cities.forget()
        self.assertFalse(cities.rows)
        self.assertTrue(cities.search("Paris"))


class ListTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyleSheet(style())

    def setUp(self):
        self.v = Pacecrest()
        self.v.notch.click()
        self.v.notch.activateWindow()
        self.app.processEvents()
        self.v.open_page("Today")
        clock.settle()
        self.v.places.refresh = lambda: None        # Never ask for real weather here.
        self.finder = self.v.today.finder
        self.finder.cities.load()
        self.finder.box.setFocus()

    def tearDown(self):
        self.v.notch.close()
        self.v.deleteLater()
        self.app.processEvents()

    def type(self, text):
        self.finder.box.setText(text)
        QTest.qWait(120)

    def names(self):
        return [getattr(row, "name", row) for row in self.finder.list.rows]

    def test_typing_opens_a_list_and_enter_takes_the_first(self):
        self.type("Tornto")
        self.assertTrue(self.finder.list.isVisible())
        self.assertEqual((self.names()[0], self.names()[-1]), ("Toronto", "Search \u201cTornto\u201d online"))
        self.assertGreaterEqual(self.finder.list.y(), 0)
        QTest.keyClick(self.finder.box, Qt.Key_Return)
        self.assertEqual(self.v.places.home["name"], "Toronto")         # The weather was still empty.
        self.assertEqual((self.finder.box.text(), self.finder.list.isVisible()), ("", False))
        self.type("Ahemdabad")
        QTest.keyClick(self.finder.box, Qt.Key_Return)
        self.assertEqual([c["name"] for c in self.v.places.clocks], ["Ahmedabad"])
        self.assertIn("World clock", self.v.status.text())

    def test_keys_and_pointer(self):
        self.type("springfield")
        rows = self.finder.list.rows
        QTest.keyClick(self.finder.box, Qt.Key_Down)
        self.assertEqual(self.finder.list.city, rows[1])
        spot = self.finder.list.pills(2)["clock"].center().toPoint()
        QTest.mouseClick(self.finder.list, Qt.LeftButton, pos=spot)
        self.assertEqual(self.v.places.clocks[0]["lat"], rows[2].lat)
        self.type("Paris")
        QTest.mouseClick(self.finder.list, Qt.LeftButton, pos=QPoint(30, 20))
        self.assertEqual(self.v.places.home["name"], "Paris")
        self.type("Rome")
        QTest.keyClick(self.finder.box, Qt.Key_Escape)      # Closes the list, not the notch.
        self.assertEqual((self.finder.list.isVisible(), self.v.is_open), (False, True))
        QTest.keyClick(self.finder.box, Qt.Key_Escape)
        self.assertFalse(self.v.is_open)

    def test_internet_only_when_asked(self):
        small = City("Smallville", "Kansas, United States", 38.0, -97.0, "America/Chicago")
        with patch("services.places.find", return_value=[small]) as find:
            self.type("Smallvile zz")
            self.assertFalse(find.called)
            self.assertEqual(self.names(), ["Search \u201cSmallvile zz\u201d online"])
            QTest.keyClick(self.finder.box, Qt.Key_Return)
            QTest.qWait(150)
            find.assert_called_once_with("Smallvile zz")
        self.assertEqual(self.names(), ["Smallville"])
        QTest.keyClick(self.finder.box, Qt.Key_Return)
        self.assertEqual(self.v.places.home["name"], "Smallville")
        with patch("services.places.find", side_effect=OSError):
            self.type("Smallvile zz")
            QTest.keyClick(self.finder.box, Qt.Key_Return)
            QTest.qWait(150)
        self.assertIn("No answer", self.names()[0])
        self.finder.came("something old", [small])          # Too late: other words were typed.
        self.assertIn("No answer", self.names()[0])


if __name__ == "__main__":
    unittest.main()
