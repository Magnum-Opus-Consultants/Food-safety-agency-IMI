from django.urls import path

from .setupcodes import IssueSetupCodeView, SetupCodeView
from .accounts import (AccountCreateView, AccountDetailView, AccountListView, AccountOptionsView, CancelPhoneView,
                       EndRoleView, GiveRoleView, SignInWarningsView, SwitchOffView, SwitchOnView)
from .staff_list import PhoneStaffListView
from .site_settings import SiteSettingSetView, SiteSettingsListView
from .views import CsrfView, LoginView, LogoutView, MeView, SetupView

urlpatterns = [
    path("auth/login", LoginView.as_view(), name="login"),
    path("auth/logout", LogoutView.as_view(), name="logout"),
    path("auth/me", MeView.as_view(), name="me"),
    path("auth/csrf", CsrfView.as_view(), name="csrf"),
    path("auth/setup-code", SetupCodeView.as_view(), name="setup-code"),                 # real sign-in S3: an open door (the code is the proof)
    path("setup", SetupView.as_view(), name="setup"),
    path("manager/site-settings", SiteSettingsListView.as_view(), name="site-settings"),
    path("phone/fsa-people", PhoneStaffListView.as_view(), name="phone-fsa-people"),   # batch A part 2, PICKLIST
    path("manager/site-settings/set", SiteSettingSetView.as_view(), name="site-settings-set"),
    path("manager/accounts/warnings", SignInWarningsView.as_view(), name="accounts-warnings"),          # real sign-in S1
    # real sign-in S2: account management (the office page's People tab is built by a later item; the contract is in the agent report)
    path("manager/accounts", AccountListView.as_view(), name="accounts"),
    path("manager/accounts/options", AccountOptionsView.as_view(), name="accounts-options"),
    path("manager/accounts/new", AccountCreateView.as_view(), name="accounts-new"),
    path("manager/accounts/<str:person_id>", AccountDetailView.as_view(), name="account"),
    path("manager/accounts/<str:person_id>/switch-off", SwitchOffView.as_view(), name="account-switch-off"),
    path("manager/accounts/<str:person_id>/switch-on", SwitchOnView.as_view(), name="account-switch-on"),
    path("manager/accounts/<str:person_id>/setup-code", IssueSetupCodeView.as_view(), name="account-setup-code"),
    path("manager/accounts/<str:person_id>/phones/<str:device_id>/cancel", CancelPhoneView.as_view(), name="account-phone-cancel"),
    path("manager/accounts/<str:person_id>/roles", GiveRoleView.as_view(), name="account-roles"),
    path("manager/accounts/<str:person_id>/roles/<str:assignment_id>/end", EndRoleView.as_view(), name="account-role-end"),
]
