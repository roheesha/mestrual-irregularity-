# tracker/views.py
import numpy as np
from django.db import transaction
from django.conf import settings

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, generics
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.exceptions import PermissionDenied

from django.core.mail import send_mail
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes, force_str
from django.contrib.auth.tokens import default_token_generator
from django.contrib.auth.models import User
from .models import Cycle, PendingUser
from .serializers import (
    CyclePredictionInputSerializer,
    SignupSerializer,
    SaveCycleSerializer,
    CycleListSerializer,
    SymptomSerializer,
    CycleReportSerializer,
)
from .ml_utils import predict_both
import secrets
from datetime import timedelta
from django.utils import timezone


# ======================================================
# AI Prediction API
# ======================================================
class CyclePredictionView(APIView):
    """
    ✅ Predict endpoint:
    - If cycle_lengths NOT sent:
        - If authenticated: fetch last N avg_cycle_length values from DB
        - If not authenticated: return error
    """
    permission_classes = [AllowAny]

    def post(self, request):
        data = request.data.copy()
        used_db_history = False

        # --------------------------------------------------
        # 0) Auto-calculate Tracking Duration (Months)
        # --------------------------------------------------
        if request.user and request.user.is_authenticated:
            first_cycle = Cycle.objects.filter(user=request.user).order_by("created_at").first()
            if first_cycle:
                from django.utils import timezone
                from datetime import date
                delta = timezone.now().date() - first_cycle.created_at.date()
                # Simple month calculation
                data["tracking_duration"] = max(0, (delta.days // 30))
            else:
                data["tracking_duration"] = 0
        else:
            # Fallback for anonymous users if allowed
            data["tracking_duration"] = data.get("tracking_duration", 0)

        # --------------------------------------------------
        # 1) If cycle_lengths missing -> try DB history
        # --------------------------------------------------
        if not data.get("cycle_lengths"):
            if request.user and request.user.is_authenticated:
                n = int(data.get("history_n", 5))

                cycles = (
                    Cycle.objects.filter(user=request.user)
                    .exclude(avg_cycle_length__isnull=True)
                    .order_by("-created_at")[:n]
                )

                cycle_lengths_from_db = [int(c.avg_cycle_length) for c in cycles][::-1]

                if len(cycle_lengths_from_db) < 2:
                    return Response(
                        {"error": "Please save at least 2 cycles first to enable prediction."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                data["cycle_lengths"] = cycle_lengths_from_db
                used_db_history = True
            else:
                return Response(
                    {
                        "error": "Please login and save at least 2 cycles first, or provide cycle lengths manually."
                    },
                    status=status.HTTP_401_UNAUTHORIZED,
                )

        # --------------------------------------------------
        # 2) Validate input
        # --------------------------------------------------
        serializer = CyclePredictionInputSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data

        # --------------------------------------------------
        # 2.5) Calculate BMI if height/weight provided
        # --------------------------------------------------
        if not validated.get("bmi"):
            h = validated.get("height")
            w = validated.get("weight")
            if h and w:
                # BMI = kg / m^2
                height_m = h / 100
                validated["bmi"] = round(w / (height_m * height_m), 2)
            else:
                # If neither is provided, serializer error would have caught it if required,
                # but let's ensure we have a fallback or error
                if not validated.get("bmi"):
                    return Response({"error": "BMI or Height/Weight required."}, status=status.HTTP_400_BAD_REQUEST)

        cycle_lengths = validated["cycle_lengths"]

        # --------------------------------------------------
        # 3) Auto calculations
        # --------------------------------------------------
        avg_cycle = round(sum(cycle_lengths) / len(cycle_lengths))
        variation = max(cycle_lengths) - min(cycle_lengths)
        cvc = round(np.std(cycle_lengths) / avg_cycle, 2)

        # Cycle status (rule-based)
        if 21 <= avg_cycle <= 35 and variation <= 2:
            cycle_status = "Regular Cycle"
        else:
            cycle_status = "Irregular Cycle"

        # Pattern disruption score
        if variation <= 1:
            disruption = 1
        elif variation <= 3:
            disruption = 3
        elif variation <= 5:
            disruption = 6
        else:
            disruption = 9

        # Inject calculated values for ML
        validated["avg_cycle_length"] = avg_cycle
        validated["cycle_length_variation"] = variation
        validated["cycle_variation_coefficient"] = cvc
        validated["pattern_disruption_score"] = disruption

        # --------------------------------------------------
        # 4) AI prediction
        # --------------------------------------------------
        result = predict_both(validated)

        # --------------------------------------------------
        # 4.5) Clinical Override Rule
        # Rule A: bleeding > 8 days + moderate/severe pain+flow
        # Rule B: missed_periods >= 3 (Amenorrhea indicator)
        # → Force "Irregular" regardless of AI model output
        # --------------------------------------------------
        bleeding_days = validated.get("avg_bleeding_days", 0)
        pain = validated.get("pain_score", 0)
        flow = validated.get("bleeding_volume_score", 0)
        missed = validated.get("missed_periods", 0)

        clinical_override = (
            # Rule A: heavy/prolonged bleeding with significant symptoms
            (
                bleeding_days > 8
                and (
                    (pain >= 7 and flow >= 3) or  # pain=high, flow=moderate+
                    (flow >= 7 and pain >= 3)      # flow=high, pain=moderate+
                )
            )
            or
            # Rule B: 3+ missed periods = serious irregularity
            missed >= 3
        )

        if clinical_override:
            result["prediction_status"] = "Irregular"
            result["confidence"] = 0.92  # High confidence — clinical rule triggered
            result["chance_of_irregularity"] = 0.92

        # --------------------------------------------------
        # 5) Irregularity type (rule-based)
        # --------------------------------------------------
        irregularity_type = None
        if result.get("prediction_status") == "Irregular":
            if avg_cycle >= 90:
                irregularity_type = "Amenorrhea"
            elif avg_cycle < 21:
                irregularity_type = "Polymenorrhea"
            elif avg_cycle > 35:
                irregularity_type = "Oligomenorrhea"
            elif (
                validated.get("avg_bleeding_days", 0) >= 7
                or validated.get("bleeding_volume_score", 0) >= 7
            ):
                irregularity_type = "Menorrhagia"
            elif validated.get("intermenstrual_episodes", 0) > 0:
                irregularity_type = "Intermenstrual Bleeding"

        # --------------------------------------------------
        # 6) Final response
        # --------------------------------------------------
        result.update(
            {
                "cycle_status": cycle_status,
                "avg_cycle_length": avg_cycle,
                "cycle_length_variation": variation,
                "cycle_variation_coefficient": cvc,
                "pattern_disruption_score": disruption,
                "irregularity_type": irregularity_type,
                "history_source": "db" if used_db_history else "user_input",
                "history_used": cycle_lengths,
                # ✅ Return calculated user values so frontend can save them
                "bmi": validated.get("bmi"),
                "height": validated.get("height"),
                "weight": validated.get("weight"),
            }
        )

        return Response(result, status=status.HTTP_200_OK)


# ======================================================
# ✅ Save Cycle History (for AddCycleHistory.jsx)
# ======================================================
class SaveCycleHistoryView(APIView):
    """
    ✅ POST /api/cycles/history/
    Body: { "cycle_lengths": [28, 30, 27] }

    Saves ONLY avg_cycle_length as history records.
    Since Cycle model has many optional fields now,
    this will work without needing prediction fields.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        cycle_lengths = request.data.get("cycle_lengths", None)

        if cycle_lengths is None:
            return Response(
                {"error": "cycle_lengths is required (example: [28, 30])."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not isinstance(cycle_lengths, list):
            return Response(
                {"error": "cycle_lengths must be a list (e.g. [28, 30])"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        cleaned = []
        for x in cycle_lengths:
            try:
                val = int(str(x).strip())
            except Exception:
                continue

            if 15 <= val <= 60:
                cleaned.append(val)

        if len(cleaned) < 2:
            return Response(
                {"error": "Please enter at least 2 valid cycle lengths (15–60 days)."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            with transaction.atomic():
                for length in cleaned:
                    Cycle.objects.create(
                        user=request.user,
                        avg_cycle_length=length,
                        # ✅ Don't set prediction fields here (they are optional)
                        # irregularity_prediction=None,
                        # irregularity_probability=None,
                    )

            return Response(
                {"message": "Cycle history saved successfully", "saved_count": len(cleaned)},
                status=status.HTTP_201_CREATED,
            )

        except Exception as e:
            return Response(
                {
                    "error": "Failed to save cycle history.",
                    "detail": str(e),
                    "fix": "Run makemigrations + migrate after updating models.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )


# ======================================================
# Save Cycle API (full cycle save after prediction)
# ======================================================
class SaveCycleView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = SaveCycleSerializer(data=request.data)

        if serializer.is_valid():
            cycle = serializer.save(user=request.user)
            return Response(
                {"message": "Cycle saved successfully", "cycle_id": cycle.id},
                status=status.HTTP_201_CREATED,
            )

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


# ======================================================
# Get User Cycles
# ======================================================
class UserCyclesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        cycles = Cycle.objects.filter(user=request.user).order_by("-created_at")
        serializer = CycleListSerializer(cycles, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


# ======================================================
# Reports
# ======================================================
class ReportsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        cycles = Cycle.objects.filter(user=request.user).order_by("-created_at")
        serializer = CycleReportSerializer(cycles, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


# ======================================================
# Save Symptoms
# ======================================================
class SymptomCreateView(generics.CreateAPIView):
    serializer_class = SymptomSerializer
    permission_classes = [IsAuthenticated]

    def perform_create(self, serializer):
        cycle = serializer.validated_data["cycle"]
        if cycle.user != self.request.user:
            raise PermissionDenied("You cannot add symptoms to another user's cycle")
        serializer.save()


# ======================================================
# Signup
# ======================================================
class SignupView(APIView):
    """
    ✅ NEW FLOW: Store signup data in PendingUser (NOT User yet)
    Email verification will complete signup by creating actual User
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = SignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        # Extract validated data (DON'T SAVE USER YET!)
        username = serializer.validated_data['username']
        email = serializer.validated_data['email']
        password = request.data.get('password')  # Get raw password to hash it
        
        # Hash the password using Django's make_password
        from django.contrib.auth.hashers import make_password
        hashed_password = make_password(password)
        
        # Generate verification token (random, unique)
        verification_token = secrets.token_urlsafe(32)
        expires_at = timezone.now() + timedelta(hours=24)
        
        # --------------------------------------------------
        # Clean up any existing pending signup for this email
        # (In case user tries to sign up twice)
        # --------------------------------------------------
        PendingUser.objects.filter(email=email).delete()
        
        # --------------------------------------------------
        # Create PendingUser (temporary, unverified storage)
        # --------------------------------------------------
        pending_user = PendingUser.objects.create(
            username=username,
            email=email,
            password=hashed_password,
            verification_token=verification_token,
            expires_at=expires_at,
        )

        # --------------------------------------------------
        # Build verification URL and send email
        # --------------------------------------------------
        verification_url = f"http://localhost:3001/verify-email/{verification_token}"
        
        send_mail(
            subject="Verify Your YourFlow Account",
            message=f"Hi {username},\n\nPlease click the link below to verify your email address and complete your signup:\n\n{verification_url}\n\nThis link expires in 24 hours.\n\nThank you!",
            from_email="noreply@yourflow.com",
            recipient_list=[email],
            fail_silently=False,
        )

        return Response(
            {
                "message": "Signup successful. Please check your email to verify your account.",
                "username": username,
                "email": email,
            },
            status=status.HTTP_201_CREATED,
        )


# ======================================================
# Verify Email
# ======================================================
class VerifyEmailView(APIView):
    """
    ✅ NEW FLOW: Verify token and CREATE actual User from PendingUser
    This endpoint FINALIZES signup - user only exists after verification
    """
    permission_classes = [AllowAny]

    def get(self, request, token):
        try:
            # Find PendingUser with matching token
            pending_user = PendingUser.objects.get(verification_token=token)
            
            # Check if token has expired
            if pending_user.expires_at < timezone.now():
                pending_user.delete()
                return Response(
                    {"error": "Verification link expired. Please sign up again."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            
            # Token is valid - CREATE the actual User account
            # Use create() not create_user() because password is already hashed
            user = User.objects.create(
                username=pending_user.username,
                email=pending_user.email,
                password=pending_user.password,  # Already hashed from SignupView
            )
            user.is_active = True  # Activate immediately upon verification
            user.save()
            
            # Delete the PendingUser (cleanup)
            pending_user.delete()
            
            return Response(
                {
                    "message": "Email verified successfully! Your account is now active. Please log in.",
                    "username": user.username,
                },
                status=status.HTTP_200_OK,
            )
        
        except PendingUser.DoesNotExist:
            return Response(
                {"error": "Invalid verification link or account already verified."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            # Log error but don't expose details
            return Response(
                {"error": f"Verification failed: {str(e)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )


# ======================================================
# Development: Quick Email Verification (Testing Only)
# ======================================================
class DevQuickVerifyView(APIView):
    """
    ✅ FOR DEVELOPMENT/TESTING ONLY
    POST /api/dev-verify/
    Body: {"email": "test@example.com"}  OR  {"username": "testuser"}
    
    Quickly completes verification and activates an account without email.
    Remove this endpoint in PRODUCTION!
    """
    permission_classes = [AllowAny]

    def post(self, request):
        # 🔴 REMOVE IN PRODUCTION
        if not settings.DEBUG:
            return Response(
                {"error": "This endpoint is only available in development mode."},
                status=status.HTTP_403_FORBIDDEN
            )

        email = request.data.get("email")
        username = request.data.get("username")
        
        if not email and not username:
            return Response(
                {"error": "Please provide 'email' (for pending signup) or 'username' (for existing user)"},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Case 1: Verify a pending signup by email
        if email:
            try:
                pending_user = PendingUser.objects.get(email=email)
                
                # Create actual User from PendingUser
                from django.contrib.auth.hashers import make_password
                user = User.objects.create_user(
                    username=pending_user.username,
                    email=pending_user.email,
                    password=pending_user.password,
                )
                user.is_active = True
                user.save()
                
                pending_user.delete()
                
                return Response(
                    {"message": f"✅ PendingUser '{email}' verified and account created for testing!"},
                    status=status.HTTP_200_OK
                )
            except PendingUser.DoesNotExist:
                return Response(
                    {"error": f"No pending signup found for '{email}'"},
                    status=status.HTTP_404_NOT_FOUND
                )
        
        # Case 2: Activate an existing user by username
        if username:
            try:
                user = User.objects.get(username=username)
                user.is_active = True
                user.save()
                return Response(
                    {"message": f"✅ User '{username}' activated for testing!"},
                    status=status.HTTP_200_OK
                )
            except User.DoesNotExist:
                return Response(
                    {"error": f"User '{username}' not found"},
                    status=status.HTTP_404_NOT_FOUND
                )

