"""Pagination opt-in via ``?page_size=`` query param.

DRF's stock ``PageNumberPagination`` ignores the ``page_size`` query
param unless ``page_size_query_param`` is set. Without that, every
client passing ``?page_size=500`` (frontend selectors, sync engine,
admin pages) silently received only ``PAGE_SIZE`` items (25 by
default). This was preexisting tech debt — surfaced during the
2.A.7 smoke on tenant AUS (~116 equipment), where the
``MaintenancePlanFormPage`` q-select rendered raw UUIDs as chips
because the equipment dropdown was truncated to 25 entries.

This class is wired as the global ``DEFAULT_PAGINATION_CLASS`` in
``settings.py``. It preserves the historical default page size
(25), so consumers that don't pass ``page_size`` see no change in
behavior. ``max_page_size = 500`` is a defensive cap to keep the
endpoint from melting if a misbehaving caller asks for everything.
"""
from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    page_size = 25
    page_size_query_param = 'page_size'
    max_page_size = 500
