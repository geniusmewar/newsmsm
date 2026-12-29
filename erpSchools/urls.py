from django.urls import path
from . import views
from . import students_views

app_name = 'erpSchools'

urlpatterns = [
    path('', views.index, name='index'),
    path("login/", views.school_login, name="school-login"),  
    path("school-dashboard/", views.school_dashboard, name="school_dashboard"),
    path("attendance/", views.attendance, name="attendance"),
    path("exams/", views.exams, name="exams"),
    path("library/", views.library, name="library"),
    path("transportation/", views.transportation, name="transportation"),
    path("fees/", views.fees, name="fees"),
    path("feedback/", views.feedback, name="feedback"),
    path("communication/", views.communication, name="communication"),
    path("homework/", views.homework, name="homework"),
    # school management urls
    path("school-profile/", views.school_profile_view, name="school_profile"),
    path("get-school-profile/", views.get_school_profile, name="get_school_profile"),
    path("academic-settings/", views.academic_settings, name="academic_settings"),
    path("school-logout/", views.school_logout, name="school_logout"),
    # employee management urls
    path("employee/", views.employees, name="employee"),
    path("employees/add/", views.add_employee, name="add_employee"),
    path("edit-employee/", views.edit_employee, name="edit_employee"),
    path("get-employee/<uuid:employee_id>/", views.get_employee, name="erpSchools_get_employee"),
    path("verify-employee/<uuid:employee_id>/", views.verify_employee, name="verify_employee"),
    path("delete-employee/<uuid:employee_id>/", views.delete_employee, name="delete_employee"),
    #student management urls
    path("get-students/", views.get_students, name="get_students"),
    path("students/", views.students, name="students"),
    path("add-student/", views.add_student, name="add_student"),
    path("edit-student/", views.edit_student, name="edit_student"),
     path("students/delete/", views.delete_student, name="delete_student"),
     path("students/import-csv/", students_views.import_students_csv, name="import_students_csv"),
     path("verify_student/", views.verify_student, name="verify_student"),
     path("toggle-student-verify/", views.toggle_student_verify, name="toggle_student_verify"),
     path("promote_students/", views.promote_students, name="promote_students"),
    # student related models edit urls
    path("students/<uuid:student_id>/address/edit/", views.edit_student_address, name="edit_student_address"),
    path("students/<uuid:student_id>/admission/edit/", views.edit_student_admission, name="edit_student_admission"),
    path("students/<uuid:student_id>/fitness/edit/", views.edit_student_fitness, name="edit_student_fitness"),
    path("students/<uuid:student_id>/old-exam/edit/", views.edit_student_old_exam, name="edit_student_old_exam"),
    path("students/<uuid:student_id>/parent-link/edit/", views.edit_student_parent_link, name="edit_student_parent_link"),
    path("students/<uuid:student_id>/welfare/edit/", views.edit_student_welfare_benefit, name="edit_student_welfare_benefit"),
    #attendance management urls
    path("save-bulk-attendance/", views.save_bulk_attendance, name="save_bulk_attendance"),
    path("attendance/pdf/daily/", views.attendance_pdf_daily, name="attendance_pdf_daily"),
    path("attendance/pdf/monthly/", views.attendance_pdf_monthly, name="attendance_pdf_monthly"),
    path("attendance/pdf/yearly/", views.attendance_pdf_yearly, name="attendance_pdf_yearly"),
    path("employee-attendance/pdf/daily/", views.employee_attendance_pdf_daily, name="employee_attendance_pdf_daily"),
    path("employee-attendance/pdf/monthly/", views.employee_attendance_pdf_monthly, name="employee_attendance_pdf_monthly"),
    path("employee-attendance/pdf/yearly/", views.employee_attendance_pdf_yearly, name="employee_attendance_pdf_yearly"),
    path("monthly-attendance/", views.monthly_attendance, name="monthly_attendance"),
    path("yearly-attendance/", views.yearly_attendance, name="yearly_attendance"),
    path("get-employee-for-attendance/", views.get_employee_for_attendance, name="erpSchools_get_employee_for_attendance"),
    path("add-employee-attendance/", views.add_employee_attendance, name="erpSchools_add_employee_attendance"),
    path("employee-monthly-attendance/", views.employee_monthly_attendance, name="erpSchools_employee_monthly_attendance"),
    path("employee-yearly-attendance/", views.employee_yearly_attendance, name="erpSchools_employee_yearly_attendance"),
    path("get-employee-for-attendance/", views.get_employee_for_attendance, name="erpSchools_get_employee_for_attendance"),
    path("get-employee-for-attendance/", views.get_employee_for_attendance, name="get_employee_for_attendance"),
    path("add-employee-attendance/", views.add_employee_attendance, name="add_employee_attendance"),
    path("employee-monthly-attendance/", views.employee_monthly_attendance, name="employee_monthly_attendance"),
    path("employee-yearly-attendance/", views.employee_yearly_attendance, name="employee_yearly_attendance"),
    #exam management urls
    path("exams-settings/", views.exams_settings, name="exams_settings"),
    path("exams-settings/<uuid:exam_id>/toggle-publish/", views.exam_toggle_publish, name="exam_toggle_publish"),
    path("exams-settings/<uuid:exam_id>/delete/", views.exam_delete, name="exam_delete"),
    path("exams-settings/<uuid:exam_id>/toggle-active/", views.exam_toggle_active, name="exam_toggle_active"),
    path("exams/schedules/<int:schedule_id>/delete/", views.delete_exam_schedule,  name="delete_exam_schedule"),
    path("exams/schedules/edit/", views.edit_exam_schedule, name="edit_exam_schedule"),
    path("exams/schedules/add/", views.add_subject_config, name="add_subject_config"),
    path("exams/results/",    views.get_exam_results,    name="get_exam_results"),
    path("exams/results/save/",    views.save_exam_result,    name="save_exam_result"),
    path("exams/grade-scales/",   views.get_grade_scales,    name="get_grade_scales"),
    path("exams/grade-scales/delete/",    views.delete_grade_scale,    name="delete_grade_scale"),
    path("exams/grade-scales/save/",    views.save_grade_scale,    name="save_grade_scale"),
    path("add_exam_schedule/",    views.add_exam_schedule,    name="add_exam_schedule"),
    path("exams/save-roll-numbers/", views.save_student_roll_numbers, name="save_student_roll_numbers"),
    #transportation management urls
    path("gps-tracking/", views.gps_tracking, name="gps_tracking"),
    path("add-transport-area/", views.add_transport_area, name="add_transport_area"),
    #wallet management urls
    path("save-school-profile/", views.save_school_profile, name="save_school_profile"),
    path("wallet/subcriptions", views.wallet_subcriptions, name="wallet-subcriptions"),
    path("wallet/", views.wallet, name="wallet"),
    #class management urls
    path("classes-settings/", views.classes_settings, name="classes_settings"),
    #section management urls
    path("sections/", views.sections, name="sections"),
    #session management urls
    path("sessions/", views.sessions, name="sessions"),
    #terms management urls
    path("terms/", views.terms, name="terms"),
    #shift management urls
    path("shifts/", views.shifts, name="shifts"),
    #medium management urls
    path("mediums/", views.mediums, name="mediums"),
    #category management urls
    path("categories/", views.categories, name="categories"),
    #religion management urls
    path("religions/", views.religions, name="religions"),
    # grade management urls
    path("grades/", views.grades, name="grades"),
    # subject management urls
    path("subjects/", views.subjects, name="subjects"),
    #stream management urls
    path("streams/", views.streams, name="streams"),
    #periods management urls
    path("periods/", views.periods, name="periods"),
    path("periods/save/", views.save_timetable, name="save_timetable"),
    path("periods/load/", views.load_timetable, name="load_timetable"),
]