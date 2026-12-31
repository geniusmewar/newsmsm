from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("organizationApp/", include("organizationApp.urls", namespace="organizationApp")),
    path("erpSchoolApp/", include("erpSchools.urls", namespace="erpSchools")),
    path("erpSchoolMobile/", include("erpSchoolMobile.urls", namespace="erpSchoolMobile")),
    path("payment/", include("gatwayApp.urls", namespace="gatwayApp")),
    path("api/schools/", include("erpSchoolsApi.urls", namespace="erpSchoolsApi")),
    path("a/", admin.site.urls),
    path("", include("coreApp.urls", namespace="coreApp")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
