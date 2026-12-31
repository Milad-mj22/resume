from django.urls import path
from . import seo, views

app_name = "portfolio"

urlpatterns = [
    path("robots.txt", seo.robots_txt, name="robots"),
    path("sitemap.xml", seo.sitemap_xml, name="sitemap"),
    path("llms.txt", seo.llms_txt, name="llms"),
    path("", views.root_redirect, name="root"),
    path("contact/", views.contact, name="contact"),
    
    # آدرس‌های مربوط به پروژه‌ها
    path("<str:lang>/projects/", views.projects_list, name="projects_list"),
    path("<str:lang>/projects/<slug:slug>/", views.project_detail, name="project"),
    path("<str:lang>/pdf/", views.export_pdf, name="export_pdf"),
    # آدرس‌های مربوط به وبلاگ
    path("<str:lang>/blog/", views.blog_list, name="blog"),
    path("<str:lang>/blog/<slug:slug>/", views.blog_detail, name="post"),
    
    # آدرس صفحه اصلی (باید آخر باشد تا با بقیه تداخل نکند)
    path("<str:lang>/", views.home, name="home"),
    path("theme/<str:theme_key>/", views.set_theme, name="set_theme"),
]
