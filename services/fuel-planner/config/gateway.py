from secrets import compare_digest

from django.conf import settings
from django.http import HttpResponseNotFound


def gateway(get_response):
    def handle(request):
        key = settings.PLANNER_KEY
        supplied = request.headers.get("X-Planner-Key", "")
        if not key or not compare_digest(supplied.encode(), key.encode()):
            return HttpResponseNotFound()
        return get_response(request)

    return handle
