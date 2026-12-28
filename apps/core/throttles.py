from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class AuthRateThrottle(AnonRateThrottle):
    scope = "auth"


class OTPRateThrottle(AnonRateThrottle):
    scope = "otp"


class SearchRateThrottle(UserRateThrottle):
    scope = "search"


class TrackEventThrottle(AnonRateThrottle):
    scope = "track"
