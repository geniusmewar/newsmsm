from .school_views_authentication import (  # noqa: E402, F401
    org_login_required,
    school_login,
    school_logout,
)
from .school_views_index import index  # noqa: E402, F401
from .school_views_role_dashboards import (  # noqa: E402, F401
    parent_dashboard,
    staff_dashboard,
    student_dashboard,
)
from .school_views_school_academic_settings import (  # noqa: E402, F401
    academic_settings,
    school_categories,
    school_classes_settings,
    school_exams_settings,
    school_grades,
    school_mediums,
    school_periods,
    school_periods_load,
    school_periods_save,
    school_religions,
    school_sections,
    school_sessions,
    school_shifts,
    school_streams,
    school_subjects,
    school_terms,
)
from .school_views_attendance import (  # noqa: E402, F401
    school_add_employee_attendance,
    school_attendance,
    school_attendance_pdf_daily,
    school_attendance_pdf_monthly,
    school_attendance_pdf_yearly,
    school_employee_attendance_pdf_daily,
    school_employee_attendance_pdf_monthly,
    school_employee_attendance_pdf_yearly,
    school_employee_monthly_attendance,
    school_employee_yearly_attendance,
    school_get_employee_for_attendance,
    school_get_students,
    school_monthly_attendanc,
    school_save_bulk_attendance,
    school_yearly_attendance,
)
from .school_views_employees import (  # noqa: E402, F401
    school_add_employee,
    school_delete_employee,
    school_edit_employee,
    school_employee,
    school_erpSchools_get_employee,
    school_get_employee,
    school_verify_employee,
)
from .school_views_examinations import (  # noqa: E402, F401
    school_add_subject_config,
    school_delete_exam_schedule,
    school_edit_exam_schedule,
    school_examinations,
    school_get_exam_results,
    school_save_exam_result,
    school_save_student_roll_numbers,
)
from .school_views_fees import (  # noqa: E402, F401
    api_add_fee_payment,
    api_fee_adjustment,
    api_fee_ledger_balance,
    api_fee_ledger_history,
    api_generate_fee_invoices,
    school_fees,
)
from .school_views_homework import (  # noqa: E402, F401
    api_delete_homework,
    api_save_homework,
    school_homework,
)
from .school_views_library import (  # noqa: E402, F401
    api_delete_book,
    api_delete_library_plan,
    api_get_book,
    api_get_book_issues,
    api_get_library_plan,
    api_get_students_for_library,
    api_issue_book,
    api_list_library_plans,
    api_return_book,
    api_save_book,
    api_save_library_plan,
    school_library,
)
from .school_views_login import org_login_required, school_login  # noqa: E402, F401
from .school_views_dashboard import school_dashboard  # noqa: E402, F401
from .school_views_profile import (  # noqa: E402, F401
    api_delete_wallet_transaction,
    api_subscribe_plan,
    api_wallet_summary,
    api_wallet_transactions,
    school_get_school_profile,
    school_profile,
    school_save_school_profile,
    school_wallet,
)
from .school_views_students import (  # noqa: E402, F401
    school_delete_student,
    school_edit_student,
    school_import_students_csv,
    school_promote_students,
    school_stuednts,
    school_toggle_student_verify,
    school_verify_student,
)
from .school_views_transportations import (  # noqa: E402, F401
    school_add_transport_area,
    school_gps_tracking,
    school_transportation,
)