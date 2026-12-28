from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import OTPVerification, User
from apps.accounts.serializers import (
    LoginSerializer,
    RegisterSerializer,
    RequestOTPSerializer,
    UserProfileSerializer,
    VerifyOTPSerializer,
)
from apps.accounts.services import issue_otp, verify_otp_code
from apps.core.audit import log_audit
from apps.core.throttles import AuthRateThrottle, OTPRateThrottle


@extend_schema(tags=["Auth"])
class RegisterView(APIView):
    """Register a new Customer or Medical Shopkeeper and issue verification OTP."""

    permission_classes = [AllowAny]
    throttle_classes = [AuthRateThrottle]

    @extend_schema(request=RegisterSerializer, responses={201: UserProfileSerializer})
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        destination = user.phone or user.email
        channel = OTPVerification.Channel.PHONE if user.phone else OTPVerification.Channel.EMAIL
        issue_otp(destination=destination, channel=channel, purpose=OTPVerification.Purpose.VERIFY, user=user)

        refresh = RefreshToken.for_user(user)
        log_audit(user, "user.registered", target=user, request=request)
        return Response(
            {
                "user": UserProfileSerializer(user).data,
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "otp_sent_to": destination,
            },
            status=status.HTTP_201_CREATED,
        )


@extend_schema(tags=["Auth"])
class LoginView(APIView):
    """Authenticate with email or phone + password and return JWT pair."""

    permission_classes = [AllowAny]
    throttle_classes = [AuthRateThrottle]

    @extend_schema(request=LoginSerializer)
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        return Response(
            {
                "user": UserProfileSerializer(data["user"]).data,
                "access": data["access"],
                "refresh": data["refresh"],
            }
        )


@extend_schema(tags=["Auth"])
class RequestOTPView(APIView):
    """Send an OTP code to an email or phone number."""

    permission_classes = [AllowAny]
    throttle_classes = [OTPRateThrottle]

    @extend_schema(request=RequestOTPSerializer)
    def post(self, request):
        serializer = RequestOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        dest = serializer.validated_data["destination"].strip()
        channel = serializer.validated_data["channel"]
        purpose = serializer.validated_data["purpose"]
        user = (
            User.objects.filter(email=dest.lower()).first()
            if channel == OTPVerification.Channel.EMAIL
            else User.objects.filter(phone=dest).first()
        )
        issue_otp(destination=dest, channel=channel, purpose=purpose, user=user)
        return Response({"detail": "OTP sent successfully.", "destination": dest})


@extend_schema(tags=["Auth"])
class VerifyOTPView(APIView):
    """Verify an OTP code; issues JWT pair when purpose is login/verify and user exists."""

    permission_classes = [AllowAny]
    throttle_classes = [OTPRateThrottle]

    @extend_schema(request=VerifyOTPSerializer)
    def post(self, request):
        serializer = VerifyOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        otp = verify_otp_code(
            destination=serializer.validated_data["destination"].strip(),
            code=serializer.validated_data["code"].strip(),
            purpose=serializer.validated_data["purpose"],
        )
        if not otp:
            return Response(
                {"detail": "Invalid or expired OTP code."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        payload = {"verified": True}
        if otp.user:
            refresh = RefreshToken.for_user(otp.user)
            payload["user"] = UserProfileSerializer(otp.user).data
            payload["access"] = str(refresh.access_token)
            payload["refresh"] = str(refresh)
        return Response(payload)


@extend_schema(tags=["Auth"])
class MeView(generics.RetrieveUpdateAPIView):
    """Retrieve or update the authenticated user's profile, location, or FCM token."""

    serializer_class = UserProfileSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user
