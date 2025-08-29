from django.urls import path

from .views import (
    GenerateQRCodeView,
    OTPLoginResetView,
    verifyOTPView,
    DisableOTPView,
    Set2FAView,
    OTPLoginView
)

urlpatterns = [
    path("generated_qr_code/", GenerateQRCodeView.as_view(), name="generated-qr-code-view"),
    path("otp_login_reset/", OTPLoginResetView.as_view(), name="otp-login-reset-view"),
    path("verify_otp/", verifyOTPView.as_view()),
    path("disable_otp/", DisableOTPView.as_view()),
    path("confirm_2fa/", Set2FAView.as_view()),
    path("otp_login/", OTPLoginView.as_view()),
]