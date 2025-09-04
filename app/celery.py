import os

# Set the default Django settings module for the 'celery' program.
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "app.settings.local")

try:
    from celery import Celery
    
    app = Celery("app")
    
    # Using a string here means the worker doesn't have to serialize
    # the configuration object to child processes.
    app.config_from_object("django.conf:settings", namespace="CELERY")
    
    # Load task modules from all registered Django apps.
    app.autodiscover_tasks()
    
except ImportError:
    # Celery not available, create a dummy app
    class DummyCelery:
        def autodiscover_tasks(self):
            pass
        
        def config_from_object(self, *args, **kwargs):
            pass
        
        def task(self, *args, **kwargs):
            def decorator(func):
                return func
            return decorator
    
    app = DummyCelery()


@app.task(bind=True, ignore_result=True)
def debug_task(self):
    print(f"Request: {self.request!r}")