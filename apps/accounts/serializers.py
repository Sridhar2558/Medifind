from django.contrib.auth import authenticate
from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import OTPVerification, User


class UserProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "phone",
            "full_name",
            "role",
            "avatar",
            "is_verified",
            "fcm_token",
            "city",
            "pincode",
            "last_lat",
            "last_lng",
            "date_joined",
        )
        read_only_fields = ("id", "email", "role", "is_verified", "date_joined")


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)
    role = serializers.ChoiceField(
        choices=[(User.Role.USER, "Customer"), (User.Role.SHOPKEEPER, "Medical Shopkeeper")],
        default=User.Role.USER,
    )

    class Meta:
        model = User
        fields = ("email", "phone", "full_name", "password", "role", "city", "pincode")

    def validate_email(self, value):
        return value.lower().strip()

    def create(self, validated_data):
        password = validated_data.pop("password")
        return User.objects.create_user(password=password, **validated_data)


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False)
    phone = serializers.CharField(required=False)
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        email = attrs.get("email")
        phone = attrs.get("phone")
        password = attrs.get("password")

        if not email and not phone:
            raise serializers.ValidationError("Provide either email or phone number.")

        if phone and not email:
            user_obj = User.objects.filter(phone=phone).first()
            if not user_obj:
                raise serializers.ValidationError("Invalid credentials.")
            email = user_obj.email

        user = authenticate(email=email.lower().strip(), password=password)
        if not user:
            raise serializers.ValidationError("Invalid credentials.")
        if not user.is_active:
            raise serializers.ValidationError("This account has been deactivated.")

        refresh = RefreshToken.for_user(user)
        return {
            "user": user,
            "access": str(refresh.access_token),
            "refresh": str(refresh),
        }


class RequestOTPSerializer(serializers.Serializer):
    destination = serializers.CharField(max_length=255)
    channel = serializers.ChoiceField(choices=OTPVerification.Channel.choices, default="phone")
    purpose = serializers.ChoiceField(choices=OTPVerification.Purpose.choices, default="verify")


class VerifyOTPSerializer(serializers.Serializer):
    destination = serializers.CharField(max_length=255)
    code = serializers.CharField(max_length=10)
    purpose = serializers.ChoiceField(choices=OTPVerification.Purpose.choices, default="verify")
