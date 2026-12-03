from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from core.models import Company, PublicCourse, User


@override_settings(MARKETPLACE_SHOW_E2E_COURSES=False)
class PublicCourseVisibilityTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        owner = User.objects.create_user(username="catalog-test-owner", role=User.Role.COURSE_ADMIN)
        test_academy = Company.objects.create(
            slug="e2e-test-academy", name="Synthetic Academy", owner=owner,
        )
        school = Company.objects.create(slug="regular-school", name="Regular School", owner=owner)
        cls.fixture = PublicCourse.objects.create(
            company=test_academy, slug="e2e-frontend-course",
            title="E2E Marketplace Course", price=100, duration_weeks=4,
        )
        cls.real = PublicCourse.objects.create(
            company=school, slug="regular-course",
            title="Regular Course", price=100, duration_weeks=4,
        )
        cls.draft = PublicCourse.objects.create(
            company=school, slug="draft-course",
            title="Draft Course", price=100, duration_weeks=4, is_active=False,
        )

    def catalog_slugs(self, **filters):
        result = self.client.get(reverse("public-courses-list"), filters)
        self.assertEqual(result.status_code, status.HTTP_200_OK, result.data)
        courses = result.data if isinstance(result.data, list) else result.data["results"]
        return {course["slug"] for course in courses}

    def test_anonymous_catalog_and_search_hide_test_and_draft_courses(self):
        self.assertEqual(self.catalog_slugs(), {self.real.slug})
        self.assertEqual(self.catalog_slugs(search=self.fixture.title), set())
        self.assertEqual(self.catalog_slugs(search=self.real.title), {self.real.slug})

    def test_anonymous_direct_link_hides_test_course_without_deleting_it(self):
        def detail(course):
            return self.client.get(reverse("public-courses-detail", args=[course.slug]))

        self.assertEqual(detail(self.fixture).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(detail(self.draft).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(detail(self.real).status_code, status.HTTP_200_OK)
        self.fixture.refresh_from_db()
        self.assertTrue(self.fixture.is_active)

    @override_settings(MARKETPLACE_SHOW_E2E_COURSES=True)
    def test_local_opt_in_keeps_fixture_available_to_playwright(self):
        self.assertEqual(self.catalog_slugs(search=self.fixture.title), {self.fixture.slug})
        result = self.client.get(reverse("public-courses-detail", args=[self.fixture.slug]))
        self.assertEqual(result.status_code, status.HTTP_200_OK)
