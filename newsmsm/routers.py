class InstitutionRouter:
    """Route all erpSchools models strictly to the 'institution' database."""

    institution_apps = {"erpschools", "erpschoolsapi"}
    default_apps = {
        "admin",
        "auth",
        "contenttypes",
        "sessions",
        "messages",
        "staticfiles",
        "coreapp",
        "gatwayapp",
        "organizationapp",
        "superadmin",
        "supergatway",
    }

    def db_for_read(self, model, **hints):
        if model._meta.app_label.lower() in self.institution_apps:
            return "institution"
        return "default"

    def db_for_write(self, model, **hints):
        if model._meta.app_label.lower() in self.institution_apps:
            return "institution"
        return "default"

    def allow_relation(self, obj1, obj2, **hints):
        db_list = {"default", "institution"}
        if obj1._state.db in db_list and obj2._state.db in db_list:
            return True
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        app = app_label.lower()
        if app in self.institution_apps:
            return db == "institution"
        if app in self.default_apps:
            return db == "default"
        return db == "default"
