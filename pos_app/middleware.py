from urllib.parse import quote
from django.conf import settings
from django.contrib.auth import logout
from django.http import HttpResponseRedirect
from django.shortcuts import resolve_url


class ForceReauthOnRestartMiddleware:
    """
    Forces re-authentication after a server restart.

    Mechanism:
    - settings.SERVER_BOOT_ID is generated when the Django process starts.
    - For authenticated users, we store that boot ID in the session as 'boot_id'.
    - On each request, if the session's boot_id != current SERVER_BOOT_ID,
      we log out the user and redirect to login.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.boot_id = getattr(settings, 'SERVER_BOOT_ID', None)

    def __call__(self, request):
        # Skip middleware processing for logout requests to avoid conflicts
        if request.path == '/logout/' or request.resolver_match and request.resolver_match.url_name == 'logout':
            response = self.get_response(request)
            return response
            
        if request.user.is_authenticated:
            session_boot_id = request.session.get('boot_id')

            # First authenticated request after login: initialize the session boot id
            if not session_boot_id:
                request.session['boot_id'] = self.boot_id
            # Subsequent requests: if the stored id differs from current process id, force reauth
            elif session_boot_id != self.boot_id:
                # Invalidate and force login again
                logout(request)
                try:
                    request.session.flush()
                except Exception:
                    # Session may already be cleared
                    pass
                login_url = resolve_url(getattr(settings, 'LOGIN_URL', '/login/'))
                next_url = request.get_full_path()
                return HttpResponseRedirect(f"{login_url}?next={quote(next_url)}")

        response = self.get_response(request)
        return response
