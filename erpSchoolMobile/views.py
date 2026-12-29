from django.shortcuts import redirect, render
from django.contrib.auth import authenticate, get_user_model, login as auth_login, logout as auth_logout

from erpSchools.models import Subject
# Create your views here.
#index
def index(request):
    return render(request, "erpSchoolMobile/school-dashboard.html")
#login
def school_login(request):
     return render(request, "erpSchoolMobile/school_login.html")
#logout
def school_logout(request):
    request.session.pop("organization_id", None)
    auth_logout(request)
    return redirect("erpSchoolMobile:login")
#school profile
def school_profile(request):
     return render(request, "erpSchoolMobile/school_profile.html")
def school_wallet(request):
     return render(request, "erpSchoolMobile/school_profile.html")
def school_get_school_profile(request):
     return render(request, "erpSchoolMobile/school_profile.html")
def school_save_school_profile(request):
     return render(request, "erpSchoolMobile/school_profile.html")
#dashboard
def school_dashboard(request):
     return render(request, "erpSchoolMobile/school-dashboard.html")
#students
def school_stuednts(request):
     return render(request, "erpSchoolMobile/students.html")
def school_import_students_csv(request):
     return render(request, "erpSchoolMobile/students.html")
def school_edit_student(request):
     return render(request, "erpSchoolMobile/students.html")
def school_delete_student(request):
     return render(request, "erpSchoolMobile/students.html")
def school_verify_student(request):
     return render(request, "erpSchoolMobile/students.html")
def school_toggle_student_verify(request):
     return render(request, "erpSchoolMobile/students.html")
def school_promote_students(request):
     return render(request, "erpSchoolMobile/students.html")
#employee
def school_employee(request):
     return render(request, "erpSchoolMobile/employees.html")
def school_add_employee(request):
     return render(request, "erpSchoolMobile/employees.html")
def school_edit_employee(request):
     return render(request, "erpSchoolMobile/employees.html")
def school_get_employee(request):
     return render(request, "erpSchoolMobile/employees.html")
def school_erpSchools_get_employee(request):
     return render(request, "erpSchoolMobile/employees.html")
def school_verify_employee(request):
     return render(request, "erpSchoolMobile/employees.html")
def school_delete_employee(request):
     return render(request, "erpSchoolMobile/employees.html")
#attendance
def school_attendance(request):
     return render(request, "erpSchoolMobile/attendance.html")
def school_get_students(request):
     return render(request, "erpSchoolMobile/attendance.html")
def school_save_bulk_attendance(request):
     return render(request, "erpSchoolMobile/attendance.html")
def school_monthly_attendanc(request):
     return render(request, "erpSchoolMobile/attendance.html")
def school_yearly_attendance(request):
     return render(request, "erpSchoolMobile/attendance.html")
def school_get_employee_for_attendance(request):
     return render(request, "erpSchoolMobile/attendance.html")
def school_add_employee_attendance(request):
     return render(request, "erpSchoolMobile/attendance.html")
def school_employee_monthly_attendance(request):
     return render(request, "erpSchoolMobile/attendance.html")
def school_employee_yearly_attendance(request):
     return render(request, "erpSchoolMobile/attendance.html")
def school_attendance_pdf_daily(request):
     return render(request, "erpSchoolMobile/attendance.html")
def school_attendance_pdf_monthly(request):
     return render(request, "erpSchoolMobile/attendance.html")
def school_attendance_pdf_yearly(request):
     return render(request, "erpSchoolMobile/attendance.html")
def school_employee_attendance_pdf_daily(request):
     return render(request, "erpSchoolMobile/attendance.html")
def school_employee_attendance_pdf_monthly(request):
     return render(request, "erpSchoolMobile/attendance.html")
def school_employee_attendance_pdf_yearly(request):
     return render(request, "erpSchoolMobile/attendance.html")
#examinations
def school_examinations(request):
      return render(request, "erpSchoolMobile/exams.html")
def school_edit_exam_schedule(request):
      return render(request, "erpSchoolMobile/exams.html")
def school_add_subject_config(request):
      return render(request, "erpSchoolMobile/exams.html")
def school_delete_exam_schedule(request):
      return render(request, "erpSchoolMobile/exams.html")
def school_save_student_roll_numbers(request):
      return render(request, "erpSchoolMobile/exams.html")
def school_save_exam_result(request):
      return render(request, "erpSchoolMobile/exams.html")
def school_get_exam_results(request):
      return render(request, "erpSchoolMobile/exams.html")
#library
def school_library(request):
      return render(request, "erpSchoolMobile/library.html")
#transportations
def school_transportation(request):
     return render(request,"erpSchoolMobile/transportations.html")
def school_gps_tracking(request):
     return render(request,"erpSchoolMobile/transportations.html")
def school_add_transport_area(request):
     return render(request,"erpSchoolMobile/transportations.html")
#fees
def school_fees(request):
     return render(request,"erpSchoolMobile/fees.html")
#homework
def school_homework(request):
     return render(request,"erpSchoolMobile/homework.html")
#settings
def academic_settings(request):
     return render(request, "erpSchoolMobile/academic_settings.html")
def school_classes_settings(request):
     return render(request, "erpSchoolMobile/classes_settings.html")
def school_sections(request):
     return render(request, "erpSchoolMobile/sections.html")
def school_sessions(request):
     return render(request, "erpSchoolMobile/sessions.html")
def school_terms(request):
     return render(request, "erpSchoolMobile/terms.html")
def school_exams_settings(request):
     return render(request, "erpSchoolMobile/exams_settings.html")
def school_shifts(request):
     return render(request, "erpSchoolMobile/shifts.html")
def school_mediums(request):
     return render(request, "erpSchoolMobile/mediums.html")
def school_categories(request):
     return render(request, "erpSchoolMobile/categories.html")

def school_subjects(request):
    subjects = Subject.objects.all()  # or filter by school/organization
    context = {
        "subjects": subjects,
    }
    return render(request, "erpSchoolMobile/subjects.html", context)
def school_religions(request):
     return render(request, "erpSchoolMobile/religions.html")
def school_periods(request):
     return render(request, "erpSchoolMobile/periods.html")
def school_periods_save(request):
     return render(request, "erpSchoolMobile/periods.html")
def school_periods_load(request):
     return render(request, "erpSchoolMobile/periods.html")
def school_streams(request):
     return render(request, "erpSchoolMobile/streams.html")
def school_grades(request):
     return render(request, "erpSchoolMobile/grades.html")

     