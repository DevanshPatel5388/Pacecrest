/**
 * @file Code.gs
 * @brief Receives contact form messages, keeps each one in a Google Sheet and emails it.
 *
 * Script properties: MAILER_KEY (same value as in Cloudflare), NOTIFY_TO (your
 * Gmail) and SHEET_ID (the spreadsheet that keeps the messages).
 */

/**
 * @brief Web app entry point, called only by the website's Pages Function.
 * @param event The POST request.
 * @return JSON with ok true once the message is saved.
 */
function doPost(event) {
  const settings = PropertiesService.getScriptProperties().getProperties();
  let data;
  try {
    data = JSON.parse(event.postData.contents);
  } catch (error) {
    return reply_(false);
  }
  if (!settings.MAILER_KEY || data.key !== settings.MAILER_KEY) return reply_(false);

  // Saved first, so a message is never lost if the email fails.
  const lock = LockService.getScriptLock();
  lock.waitLock(20000);
  let row;
  let sheet;
  try {
    sheet = SpreadsheetApp.openById(settings.SHEET_ID).getSheets()[0];
    if (sheet.getLastRow() === 0) sheet.appendRow(['Time', 'Name', 'Email', 'Reason', 'Message', 'Emailed']);
    sheet.appendRow([new Date(), cell_(data.name), cell_(data.email), cell_(data.reason), cell_(data.message), 'no']);
    row = sheet.getLastRow();
  } finally {
    lock.releaseLock();
  }

  try {
    MailApp.sendEmail({
      to: settings.NOTIFY_TO,
      replyTo: String(data.email),
      name: 'Pacecrest website',
      subject: ('Pacecrest: ' + data.reason + ' from ' + data.name).replace(/[\r\n]+/g, ' ').slice(0, 150),
      body: 'Name: ' + data.name + '\nEmail: ' + data.email + '\nReason: ' + data.reason + '\n\n' + data.message,
    });
    sheet.getRange(row, 6).setValue('yes');
  } catch (error) {
    console.error(error);
  }
  return reply_(true);
}

/** @brief Keep text from being read as a spreadsheet formula. */
function cell_(value) {
  const text = String(value || '');
  return /^[=+\-@\t\r]/.test(text) ? "'" + text : text;
}

/** @brief The JSON answer. */
function reply_(ok) {
  return ContentService.createTextOutput(JSON.stringify({ ok: ok })).setMimeType(ContentService.MimeType.JSON);
}

/** @brief Run once in the editor to grant permission and check that mail arrives. */
function sendTest() {
  const settings = PropertiesService.getScriptProperties().getProperties();
  SpreadsheetApp.openById(settings.SHEET_ID).getName();
  MailApp.sendEmail(settings.NOTIFY_TO, 'Pacecrest: test', 'The contact form mailer works.');
}
