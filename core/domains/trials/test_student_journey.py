from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from core.models import Branch, Company, Course, Group, Payment, Student, TrialLead, User


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.PBKDF2PasswordHasher"],
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                       "LOCATION": "sanak-student-journey"}},
)
class StudentJourneyTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.password = "Local-journey-test-only!"
        cls.admin = User.objects.create_user(
            username="local_journey_admin", password=cls.password, role=User.Role.COURSE_ADMIN,
        )
        cls.company = Company.objects.create(name="Journey test company", slug="local-journey", owner=cls.admin, branch_limit=2)
        cls.admin.company = cls.company
        cls.admin.save(update_fields=["company"])
        cls.branch = Branch.objects.create(company=cls.company, name="Main", is_main=True)
        cls.admin.branches.add(cls.branch)
        course = Course.objects.create(title="Journey course", price=4500, duration_weeks=4)
        course.admins.add(cls.admin)
        cls.group = Group.objects.create(name="Journey group", company=cls.company, branch=cls.branch, course=course)

    def login(self):
        response = self.client.post(reverse("auth-login"), {
            "username": self.admin.username, "password": self.password,
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {response.data['token']}")
        self.client.cookies["eduosh_branch"] = str(self.branch.pk)

    def make_attended_lead(self):
        self.login()
        created = self.client.post(reverse("trial-leads-list"), {
            "full_name": "Айдана Тестова", "phone": "+996700000001",
        }, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        self.assertEqual(created.data["status"], "new")
        lead_id = created.data["id"]
        detail = reverse("trial-leads-detail", args=[lead_id])
        booked = self.client.patch(detail, {"status": "trial_scheduled", "trial_date": "2026-12-03"}, format="json")
        self.assertEqual(booked.status_code, status.HTTP_200_OK, booked.data)
        self.assertEqual(booked.data["status"], "trial_scheduled")
        attended = self.client.patch(detail, {"status": "attended"}, format="json")
        self.assertEqual(attended.status_code, status.HTTP_200_OK, attended.data)
        self.assertTrue(attended.data["trial_attended"])
        return lead_id

    def test_existing_journey_keeps_identity_group_and_payment(self):
        lead_id = self.make_attended_lead()
        detail = reverse("trial-leads-detail", args=[lead_id])
        preset = self.client.patch(detail, {"status": "converted", "group_assigned": self.group.pk}, format="json")
        self.assertEqual(preset.status_code, status.HTTP_200_OK, preset.data)
        convert = reverse("trial-leads-convert-to-student", args=[lead_id])
        response = self.client.post(convert, {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        student = response.data["student"]
        self.assertEqual((student["first_name"], student["last_name"], student["phone"]),
                         ("Айдана", "Тестова", "+996700000001"))
        self.assertEqual(student["groups"], [self.group.pk])
        again = self.client.post(convert, {}, format="json")
        self.assertEqual(again.status_code, status.HTTP_200_OK, again.data)
        self.assertFalse(again.data["created"])
        self.assertEqual(again.data["student"]["id"], student["id"])
        self.assertEqual(Student.objects.filter(company=self.company).count(), 1)
        self.assertEqual(TrialLead.objects.get(pk=lead_id).status, TrialLead.Status.CONVERTED)

        paid = self.client.post(reverse("payments-list"), {
            "student": student["id"], "group": self.group.pk,
            "status": "paid", "amount": "4500.00", "paid_at": "2026-12-03",
        }, format="json")
        self.assertEqual(paid.status_code, status.HTTP_201_CREATED, paid.data)
        saved = Payment.objects.get(pk=paid.data["id"])
        self.assertEqual((saved.branch_id, saved.group_id, saved.student_id),
                         (self.branch.pk, self.group.pk, student["id"]))
        self.assertEqual(str(saved.amount), "4500.00")

    def test_attended_lead_can_be_enrolled_without_presetting_converted_status(self):
        lead_id = self.make_attended_lead()
        convert = reverse("trial-leads-convert-to-student", args=[lead_id])
        response = self.client.post(convert, {"group_id": self.group.pk}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["student"]["groups"], [self.group.pk])
        lead = TrialLead.objects.get(pk=lead_id)
        self.assertEqual(lead.status, TrialLead.Status.CONVERTED)
        self.assertEqual(lead.group_assigned_id, self.group.pk)
        again = self.client.post(convert, {"group_id": self.group.pk}, format="json")
        self.assertEqual(again.status_code, status.HTTP_200_OK, again.data)
        self.assertFalse(again.data["created"])
        self.assertEqual(again.data["student"]["id"], response.data["student"]["id"])

    def test_enrollment_rejects_group_in_another_branch_without_converting(self):
        lead_id = self.make_attended_lead()
        other_branch = Branch.objects.create(company=self.company, name="Other")
        other_group = Group.objects.create(
            name="Other group", company=self.company, branch=other_branch, course=self.group.course,
        )
        response = self.client.post(
            reverse("trial-leads-convert-to-student", args=[lead_id]),
            {"group_id": other_group.pk}, format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertEqual(response.data["detail"], "trial_group_unavailable")
        self.assertEqual(TrialLead.objects.get(pk=lead_id).status, TrialLead.Status.ATTENDED)
        self.assertFalse(Student.objects.filter(company=self.company).exists())

    def test_enrollment_requires_attendance(self):
        self.login()
        lead = TrialLead.objects.create(
            full_name="Future student", phone="+996700000002",
            company=self.company, branch=self.branch, status=TrialLead.Status.TRIAL_SCHEDULED,
            trial_date="2026-12-03",
        )
        response = self.client.post(
            reverse("trial-leads-convert-to-student", args=[lead.pk]),
            {"group_id": self.group.pk}, format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertEqual(response.data["detail"], "trial_attendance_required")
        self.assertFalse(Student.objects.filter(company=self.company).exists())
