from django.apps import AppConfig


class ErpSchoolsConfig(AppConfig):
    name = 'erpSchools'

    def ready(self):
        # Import the Student model (defined in student_models.py) so that
        # 'erpSchools.Student' is registered in the app registry and the
        # lazy relations referencing it from models.py can be resolved.
        import erpSchools.student_models  # noqa: F401
