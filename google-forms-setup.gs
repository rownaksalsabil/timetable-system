/**
 * ONE-TIME SETUP for the School Timetable Management System's data-entry forms.
 *
 * This creates two Google Forms (Teacher Information + Subject Requirement),
 * each linked to its own response Spreadsheet, plus an "Import Ready" tab on
 * each spreadsheet that always has headers matching the Timetable System's
 * Excel import columns exactly — so you never have to rename anything by
 * hand. A trigger keeps "Import Ready" in sync every time someone submits.
 *
 * HOW TO USE
 * 1. Go to https://script.google.com -> New project
 * 2. Delete the placeholder code, paste this whole file in
 * 3. Click Run > setupForms (top toolbar). First run will ask you to
 *    authorize — click "Advanced" -> "Go to (project name)" -> Allow.
 *    (This warning is normal for a script you wrote/pasted yourself.)
 * 4. Open View > Logs (or Executions) to get the two form links:
 *      - "Edit" link: for you, to review/tweak the form
 *      - "Fill out" link: share this with teachers/staff
 *
 * TO IMPORT DATA LATER
 * Open either response spreadsheet -> click the "Import Ready" tab ->
 * File > Download > Microsoft Excel (.xlsx) -> upload that file in the
 * admin panel's Import Excel tab. The backend automatically reads the
 * "Import Ready" sheet specifically, so it's safe that the workbook also
 * contains the raw "Form responses 1" tab.
 */

var TEACHER_COLUMNS = [
  "name", "designation", "employment_type", "max_classes_per_week",
  "sunday_start", "sunday_end",
  "monday_start", "monday_end",
  "tuesday_start", "tuesday_end",
  "wednesday_start", "wednesday_end",
  "thursday_start", "thursday_end",
  "friday_start", "friday_end",
  "saturday_start", "saturday_end",
];

var TEACHER_TITLE_TO_COLUMN = {
  "Teacher's full name": "name",
  "Designation": "designation",
  "Employment type": "employment_type",
  "Maximum classes per week": "max_classes_per_week",
  "Sunday start time": "sunday_start",
  "Sunday end time": "sunday_end",
  "Monday start time": "monday_start",
  "Monday end time": "monday_end",
  "Tuesday start time": "tuesday_start",
  "Tuesday end time": "tuesday_end",
  "Wednesday start time": "wednesday_start",
  "Wednesday end time": "wednesday_end",
  "Thursday start time": "thursday_start",
  "Thursday end time": "thursday_end",
  "Friday start time": "friday_start",
  "Friday end time": "friday_end",
  "Saturday start time": "saturday_start",
  "Saturday end time": "saturday_end",
};

var REQUIREMENT_COLUMNS = ["standard", "section", "subject_name", "teacher_name", "periods_per_week"];

var REQUIREMENT_TITLE_TO_COLUMN = {
  "Standard (e.g. VI)": "standard",
  "Section (e.g. A, or A,B, or all)": "section",
  "Subject": "subject_name",
  "Teacher's name": "teacher_name",
  "Periods per week": "periods_per_week",
};

function setupForms() {
  var teacherForm = buildTeacherForm();
  var requirementForm = buildRequirementForm();

  Logger.log("=== Teacher Information form ===");
  Logger.log("Edit: " + teacherForm.getEditUrl());
  Logger.log("Fill out (share this link): " + teacherForm.getPublishedUrl());
  Logger.log("");
  Logger.log("=== Subject Requirement form ===");
  Logger.log("Edit: " + requirementForm.getEditUrl());
  Logger.log("Fill out (share this link): " + requirementForm.getPublishedUrl());
}

function buildTeacherForm() {
  var form = FormApp.create("Teacher Information");
  form.setDescription("One entry per teacher. Write your name exactly the same way every time.");

  form.addTextItem().setTitle("Teacher's full name").setRequired(true);
  form.addTextItem().setTitle("Designation");

  var employment = form.addMultipleChoiceItem().setTitle("Employment type").setRequired(true);
  employment.setChoices([employment.createChoice("Full-Time"), employment.createChoice("Part-Time")]);

  var numberValidation = FormApp.createTextValidation()
    .setHelpText("Enter a whole number.")
    .requireWholeNumber()
    .build();
  form.addTextItem().setTitle("Maximum classes per week").setValidation(numberValidation);

  // Both full-time and part-time teachers see the hours page: full-timers
  // only fill the days they arrive late or leave early.
  form
    .addPageBreakItem()
    .setTitle("Hours")
    .setHelpText(
      "FULL-TIME: leave a day blank if you are there all day. Only fill a day you arrive late or leave early " +
      "(for example Sunday end time 12:00).\n" +
      "PART-TIME: fill BOTH start and end time for every day you work. A blank day means you don't come.");

  var days = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  days.forEach(function (day) {
    form.addTimeItem().setTitle(day + " start time");
    form.addTimeItem().setTitle(day + " end time");
  });

  var ss = SpreadsheetApp.create("Teacher Information — Responses");
  form.setDestination(FormApp.DestinationType.SPREADSHEET, ss.getId());
  prepareImportReadySheet(ss, TEACHER_COLUMNS);

  ScriptApp.newTrigger("onTeacherFormSubmit").forForm(form).onFormSubmit().create();
  PropertiesService.getScriptProperties().setProperty("TEACHER_SS_ID", ss.getId());

  return form;
}

function buildRequirementForm() {
  var form = FormApp.create("Subject Requirement");
  form.setDescription("One entry per class-subject-teacher combination.");

  form.addTextItem().setTitle("Standard (e.g. VI)").setRequired(true);
  form.addTextItem().setTitle("Section (e.g. A, or A,B, or all)")
    .setHelpText("Leave blank only if this standard has a single section.");
  form.addTextItem().setTitle("Subject").setRequired(true);
  form.addTextItem().setTitle("Teacher's name").setRequired(true);

  var numberValidation = FormApp.createTextValidation()
    .setHelpText("Enter a whole number.")
    .requireWholeNumber()
    .build();
  form.addTextItem().setTitle("Periods per week").setRequired(true).setValidation(numberValidation);

  var ss = SpreadsheetApp.create("Subject Requirement — Responses");
  form.setDestination(FormApp.DestinationType.SPREADSHEET, ss.getId());
  prepareImportReadySheet(ss, REQUIREMENT_COLUMNS);

  ScriptApp.newTrigger("onRequirementFormSubmit").forForm(form).onFormSubmit().create();
  PropertiesService.getScriptProperties().setProperty("REQUIREMENT_SS_ID", ss.getId());

  return form;
}

function prepareImportReadySheet(ss, columns) {
  var sheet = ss.insertSheet("Import Ready");
  sheet.appendRow(columns);
  sheet.setFrozenRows(1);
  // Put it first so a plain "download whole workbook" still opens to the
  // right data if someone doesn't specifically click the tab.
  ss.setActiveSheet(sheet);
  ss.moveActiveSheet(1);
}

function onTeacherFormSubmit(e) {
  appendMappedRow(e, "TEACHER_SS_ID", TEACHER_COLUMNS, TEACHER_TITLE_TO_COLUMN);
}

function onRequirementFormSubmit(e) {
  appendMappedRow(e, "REQUIREMENT_SS_ID", REQUIREMENT_COLUMNS, REQUIREMENT_TITLE_TO_COLUMN);
}

function appendMappedRow(e, ssPropertyKey, columns, titleToColumn) {
  var ssId = PropertiesService.getScriptProperties().getProperty(ssPropertyKey);
  var ss = SpreadsheetApp.openById(ssId);
  var sheet = ss.getSheetByName("Import Ready");

  var rowData = {};
  e.response.getItemResponses().forEach(function (itemResponse) {
    var title = itemResponse.getItem().getTitle();
    var column = titleToColumn[title];
    if (column) {
      var value = itemResponse.getResponse();
      // Time items can come back as "HH:MM:SS" — trim to HH:MM to match
      // the backend's expected format.
      if (typeof value === "string" && /^\d{2}:\d{2}:\d{2}$/.test(value)) {
        value = value.slice(0, 5);
      }
      rowData[column] = value;
    }
  });

  var row = columns.map(function (col) {
    return rowData[col] || "";
  });
  sheet.appendRow(row);
}
