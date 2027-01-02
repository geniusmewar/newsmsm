from django.urls import path
from . import views

app_name = "erpSchoolMobile"

urlpatterns = [
    path('', views.index, name='index'),
    path("login/", views.school_login, name="login"),  
    path("school_logout/", views.school_logout, name="logout"),
    #role based dashboard
    path("staff-dashboard/", views.staff_dashboard, name="staff_dashboard"),
    path("parent-dashboard/", views.parent_dashboard, name="parent_dashboard"),
    path("student-dashboard/", views.student_dashboard, name="student_dashboard"),
    #school profile
    path("school_profile/", views.school_profile, name="school-profile"),  
    path("school_wallet/", views.school_wallet, name="school-wallet"),  
    path("school_get_profile/", views.school_get_school_profile, name="school-get-profile"),  
    path("school_save_profile/", views.school_save_school_profile, name="school-save-profile"),
    #dashboard 
    path("school-dashboard/", views.school_dashboard, name="school-dashboard"), 
    #students 
    path("school_students/", views.school_stuednts, name="school-students"),
    path("school_import_students_csv/", views.school_import_students_csv, name="school-import-students-csv"),  
    path("school_edit_student/", views.school_edit_student, name="school-edit-student"),  
    path("school_delete_student/", views.school_delete_student, name="school-delete-student"),  
    path("school_verify_student/", views.school_verify_student, name="school-verify-student"),  
    path("school_toggle_student_verify/", views.school_toggle_student_verify, name="school-toggle-student-verify"),  
    path("school_promote_students/", views.school_promote_students, name="school-promote_students"),  
    path("students/<uuid:student_id>/address/edit/", views.school_stuednts, name="edit_student_address"),  
    path("students/<uuid:student_id>/admission/edit/", views.school_stuednts, name="edit_student_admission"),
    path("students/<uuid:student_id>/fitness/edit/", views.school_stuednts, name="edit_student_fitness"),
    path("students/<uuid:student_id>/old-exam/edit/", views.school_stuednts, name="edit_student_old_exam"),
    path("students/<uuid:student_id>/parent-link/edit/", views.school_stuednts, name="edit_student_parent_link"),
    path("students/<uuid:student_id>/welfare/edit/", views.school_stuednts, name="edit_student_welfare_benefit"),
    #employees   
    path("employee/", views.school_employee, name="employee"),  
    path("add_employee/", views.school_add_employee, name="add_employee"),  
    path("edit_employee/", views.school_edit_employee, name="edit_employee"),  
    path("erpSchools_get_employee/", views.school_erpSchools_get_employee, name="erpSchools_get_employee"),  
    path("get-employee/<uuid:employee_id>/", views.school_get_employee, name="erpSchools_get_employee"),
    path("verify-employee/<uuid:employee_id>/", views.school_verify_employee, name="verify_employee"),
    path("delete-employee/<uuid:employee_id>/", views.school_delete_employee, name="delete_employee"),
    #attendance
    path("attendance/", views.school_attendance, name="attendance"),  
    path("get_students/", views.school_get_students, name="get_students"),  
    path("save_bulk_attendance/", views.school_save_bulk_attendance, name="save_bulk_attendance"),  
    path("monthly_attendance/", views.school_monthly_attendanc, name="monthly_attendance"),  
    path("yearly_attendance/", views.school_yearly_attendance, name="yearly_attendance"),  
    path("get_employee_for_attendance/", views.school_get_employee_for_attendance, name="get_employee_for_attendance"),  
    path("add_employee_attendance/", views.school_add_employee_attendance, name="add_employee_attendance"),  
    path("employee_monthly_attendance/", views.school_employee_monthly_attendance, name="employee_monthly_attendance"),  
    path("employee_yearly_attendance/", views.school_employee_yearly_attendance, name="employee_yearly_attendance"),  
    path("attendance_pdf_daily/", views.school_attendance_pdf_daily, name="attendance_pdf_daily"),  
    path("attendance_pdf_monthly/", views.school_attendance_pdf_monthly, name="attendance_pdf_monthly"),  
    path("attendance_pdf_yearly/", views.school_attendance_pdf_yearly, name="attendance_pdf_yearly"),  
    path("employee_attendance_pdf_daily/", views.school_employee_attendance_pdf_daily, name="employee_attendance_pdf_daily"),  
    path("employee_attendance_pdf_monthly/", views.school_employee_attendance_pdf_monthly, name="employee_attendance_pdf_monthly"),  
    path("employee_attendance_pdf_yearly/", views.school_employee_attendance_pdf_yearly, name="employee_attendance_pdf_yearly"), 
    #examination
    path("exams/", views.school_examinations, name="exams"), 
    path("edit_exam_schedule/", views.school_edit_exam_schedule, name="edit_exam_schedule"), 
    path("add_subject_config/", views.school_add_subject_config, name="add_subject_config"), 
    path("delete_exam_schedule/", views.school_delete_exam_schedule, name="delete_exam_schedule"), 
    path("save_student_roll_numbers/", views.school_save_student_roll_numbers, name="save_student_roll_numbers"), 
    path("save_exam_result/", views.school_save_exam_result, name="save_exam_result"), 
    path("get_exam_results/", views.school_get_exam_results, name="get_exam_results"), 
    #library 
    path("library/", views.school_library, name="library"),  
    #transportations 
    path("transportation/", views.school_transportation, name="transportation"),  
    path("gps_tracking/", views.school_gps_tracking, name="gps_tracking"),  
    path("add_transport_area/", views.school_add_transport_area, name="add_transport_area"),  
    #fees
    path("fees/", views.school_fees, name="fees"),  
    #homework
    path("homework/", views.school_homework, name="homework"),  
    #academic settings  
    path("academic_settings/", views.academic_settings, name="academic_settings"),  
    path("classes_settings/", views.school_classes_settings, name="classes_settings"),  
    path("sections/", views.school_sections, name="sections"),  
    path("sessions/", views.school_sessions, name="sessions"),  
    path("terms/", views.school_terms, name="terms"),  
    path("exams_settings/", views.school_exams_settings, name="exams_settings"),  
    path("shifts/", views.school_shifts, name="shifts"),  
    path("mediums/", views.school_mediums, name="mediums"),  
    path("categories/", views.school_categories, name="categories"),  
    path("subjects/", views.school_subjects, name="subjects"),  
    path("religions/", views.school_religions, name="religions"),  
    path("periods/", views.school_periods, name="periods"),  
     path("periods/save/", views.school_periods_save, name="save_timetable"),
    path("periods/load/", views.school_periods_load, name="load_timetable"),
    path("streams/", views.school_streams, name="streams"),  
    path("grades/", views.school_grades, name="grades"),  

   
   
]