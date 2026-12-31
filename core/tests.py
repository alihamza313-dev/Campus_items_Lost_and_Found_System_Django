"""
Automated tests: run with  python manage.py test
They click through the whole project like a user would (register -> post -> claim -> approve -> handover).
"""
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from claims.models import Claim
from items.models import Category, CampusLocation, Item

PW = "Demo@12345"


def make_user(email, role="student", name="Test User"):
    return User.objects.create_user(email, name, PW, role=role)


class FlowTests(TestCase):
    def setUp(self):
        self.finder = make_user("finder@pucit.edu.pk", name="Finder One")
        self.owner = make_user("owner@pucit.edu.pk", name="Owner Two")
        self.custodian = make_user("cust@pucit.edu.pk", "custodian", "Custo Dian")
        self.admin = make_user("adm@pucit.edu.pk", "admin", "Ad Min")
        self.cat = Category.objects.first()
        self.loc = CampusLocation.objects.first()

    def login(self, user):
        self.client.logout()
        self.assertTrue(self.client.login(username=user.university_email, password=PW))

    def post_item(self, **extra):
        data = {"report_type": "found", "title": "Black wallet", "category_id": self.cat.pk,
                "location_id": self.loc.pk, "incident_date": str(timezone.localdate()),
                "description": "A black leather wallet", "hidden_detail": "Blue sticker inside",
                "form_token": ""}
        data.update(extra)
        # a form token is needed: open the page first so one is issued
        page = self.client.get(reverse("item_new"))
        self.assertEqual(page.status_code, 200)
        import re
        m = re.search(r'name="form_token" value="([^"]+)"', page.content.decode())
        data["form_token"] = m.group(1) if m else ""
        return self.client.post(reverse("item_new"), data, follow=True)

    def test_public_pages(self):
        for name in ("home_index", "help_index", "login", "register"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.assertEqual(self.client.get("/nope").status_code, 404)
        self.assertEqual(self.client.get(reverse("items_search")).status_code, 302)   # search needs a login

    def test_register_needs_admin_approval(self):
        r = self.client.post(reverse("register"), {
            "full_name": "New Student", "email": "new@pucit.edu.pk", "student_id": "",
            "phone": "", "password": PW, "password_confirm": PW}, follow=True)
        self.assertContains(r, "must approve")
        # before approval: login is refused
        r = self.client.post(reverse("login"), {"email": "new@pucit.edu.pk", "password": PW})
        self.assertContains(r, "waiting for admin approval", status_code=403)
        # the admin approves
        new = User.objects.get(university_email="new@pucit.edu.pk")
        self.assertEqual(new.account_status, "pending")
        self.login(self.admin)
        self.assertContains(self.client.get(reverse("admin_dashboard")), "awaiting approval")
        self.assertContains(self.client.get(reverse("admin_user_show", args=[new.pk])), "Approve")
        self.client.post(reverse("admin_user_approve", args=[new.pk]), follow=True)
        new.refresh_from_db(); self.assertEqual(new.account_status, "active")
        # after approval: login works
        self.client.logout()
        r = self.client.post(reverse("login"), {"email": "new@pucit.edu.pk", "password": PW}, follow=True)
        self.assertContains(r, "Hello, New")

    def test_reject_registration(self):
        self.client.post(reverse("register"), {"full_name": "Fake Person", "email": "fake@pucit.edu.pk",
                         "password": PW, "password_confirm": PW})
        fake = User.objects.get(university_email="fake@pucit.edu.pk")
        self.login(self.admin)
        self.client.post(reverse("admin_user_reject", args=[fake.pk]), follow=True)
        self.client.logout()
        r = self.client.post(reverse("login"), {"email": "fake@pucit.edu.pk", "password": PW})
        self.assertEqual(r.status_code, 401)
        # a normal student cannot approve anyone
        self.login(self.finder)
        self.assertEqual(self.client.post(reverse("admin_user_approve", args=[fake.pk])).status_code, 403)

    def test_bad_domain_refused(self):
        r = self.client.post(reverse("register"), {
            "full_name": "Bad", "email": "bad@gmail.com", "password": PW, "password_confirm": PW})
        self.assertEqual(r.status_code, 422)

    def test_dashboard_profile(self):
        self.login(self.finder)
        for name in ("dashboard", "profile", "my_items", "my_claims", "messages_inbox", "notifications_index"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_full_claim_flow(self):
        # finder posts a found item with a photo
        self.login(self.finder)
        from io import BytesIO
        from PIL import Image
        buf = BytesIO(); Image.new("RGB", (40, 40), "red").save(buf, "PNG")
        r = self.post_item(images=SimpleUploadedFile("a.png", buf.getvalue(), content_type="image/png"))
        self.assertContains(r, "Your listing was posted")
        item = Item.objects.get()
        self.assertEqual(item.images.count(), 1)
        self.assertEqual(self.client.get(reverse("item_show", args=[item.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("item_edit", args=[item.pk])).status_code, 200)
        self.assertContains(self.client.get(reverse("items_search") + "?q=wallet"), "Black wallet")

        # owner claims it
        self.login(self.owner)
        self.assertContains(self.client.get(reverse("item_show", args=[item.pk])), "Claim this item")
        page = self.client.get(reverse("claim_form", args=[item.pk]))
        self.assertEqual(page.status_code, 200)
        import re
        token = re.search(r'name="form_token" value="([^"]+)"', page.content.decode()).group(1)
        r = self.client.post(reverse("claim_form", args=[item.pk]), {
            "ownership_details": "It has a blue sticker inside and my cards", "proof_description": "receipt",
            "form_token": token,
            "proof": SimpleUploadedFile("p.pdf", b"%PDF-1.4 test", content_type="application/pdf")}, follow=True)
        claim = Claim.objects.get()
        self.assertEqual(claim.claim_status, "pending")
        self.assertEqual(self.client.get(reverse("claim_show", args=[claim.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("item_show", args=[item.pk])).status_code, 200)

        # custodian reviews and approves
        self.login(self.custodian)
        for name, args in (("review_queue", []), ("custodian_dashboard", []), ("review_item", [item.pk]),
                           ("claim_show", [claim.pk])):
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 200, name)
        r = self.client.post(reverse("claim_approve", args=[claim.pk]), {"reason": "Matches the detail"}, follow=True)
        claim.refresh_from_db(); item.refresh_from_db()
        self.assertEqual(claim.claim_status, "approved")
        self.assertEqual(item.item_status, "ready_for_handover")

        # handover
        self.assertEqual(self.client.get(reverse("handover_page", args=[claim.pk])).status_code, 200)
        when = (timezone.localtime() + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
        self.client.post(reverse("handover_schedule", args=[claim.pk]), {"scheduled_at": when}, follow=True)
        page = self.client.get(reverse("handover_page", args=[claim.pk]))
        self.assertContains(page, "Confirm handover")
        self.client.post(reverse("handover_complete", args=[claim.pk]), {"id_verified": "1", "notes": "ID seen"}, follow=True)
        item.refresh_from_db()
        self.assertEqual(item.item_status, "recovered")

    def test_messaging_and_reports(self):
        self.login(self.finder)
        self.post_item(report_type="lost", hidden_detail="")      # anyone may message the poster of a LOST item
        item = Item.objects.get()
        self.login(self.owner)
        url = reverse("message_thread", args=[item.pk, self.finder.pk])
        page = self.client.get(url)
        self.assertEqual(page.status_code, 200)
        import re
        token = re.search(r'name="form_token" value="([^"]+)"', page.content.decode()).group(1)
        self.client.post(url, {"message_text": "Hi, is this mine?", "form_token": token}, follow=True)
        self.assertContains(self.client.get(url), "Hi, is this mine?")
        self.assertEqual(self.client.get(reverse("messages_inbox")).status_code, 200)
        # report the item
        rp = reverse("report_item", args=[item.pk])
        page = self.client.get(rp)
        self.assertEqual(page.status_code, 200)
        token = re.search(r'name="form_token" value="([^"]+)"', page.content.decode()).group(1)
        self.client.post(rp, {"reason": "spam", "details": "x", "form_token": token}, follow=True)
        self.assertEqual(self.client.get(reverse("report_user", args=[self.finder.pk])).status_code, 200)

        # admin panel
        self.login(self.admin)
        for name in ("admin_dashboard", "admin_users_list", "admin_items_list", "admin_lookups",
                     "admin_reports_list", "admin_staff_new"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.assertEqual(self.client.get(reverse("admin_user_show", args=[self.owner.pk])).status_code, 200)
        from moderation.models import Report
        rep = Report.objects.get()
        self.assertEqual(self.client.get(reverse("admin_report_show", args=[rep.pk])).status_code, 200)

    def test_permissions(self):
        self.login(self.finder)
        self.assertEqual(self.client.get(reverse("admin_dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("review_queue")).status_code, 403)
        self.client.logout()
        r = self.client.get(reverse("dashboard"))
        self.assertEqual(r.status_code, 302)


class MoreTests(FlowTests):
    """Extra clicks: reject/withdraw, close/recovered, admin actions, evidence, notifications."""

    def _found_item_with_claim(self):
        self.login(self.finder); self.post_item(); item = Item.objects.get()
        self.login(self.owner)
        import re
        page = self.client.get(reverse("claim_form", args=[item.pk]))
        token = re.search(r'name="form_token" value="([^"]+)"', page.content.decode()).group(1)
        self.client.post(reverse("claim_form", args=[item.pk]),
                         {"ownership_details": "A blue sticker inside the wallet", "form_token": token})
        return item, Claim.objects.get()

    def test_withdraw_and_reject(self):
        item, claim = self._found_item_with_claim()
        self.client.post(reverse("claim_withdraw", args=[claim.pk]), follow=True)
        claim.refresh_from_db(); self.assertEqual(claim.claim_status, "withdrawn")

    def test_reject(self):
        item, claim = self._found_item_with_claim()
        self.login(self.custodian)
        self.client.post(reverse("claim_reject", args=[claim.pk]), {"reason": "Does not match"}, follow=True)
        claim.refresh_from_db(); self.assertEqual(claim.claim_status, "rejected")
        # the claimant got a notification and can open the page
        self.login(self.owner)
        self.assertContains(self.client.get(reverse("notifications_index")), "claim")
        self.client.post(reverse("notifications_read_all_submit"), follow=True)

    def test_evidence_access(self):
        item, claim = self._found_item_with_claim()
        from claims.models import PrivateEvidence
        ev = PrivateEvidence.objects.get(evidence_type="item_detail")
        self.login(self.custodian)
        self.assertEqual(self.client.get(reverse("evidence_show", args=[ev.pk])).status_code, 200)
        self.login(self.owner)                                      # a normal student must not see it
        self.assertIn(self.client.get(reverse("evidence_show", args=[ev.pk])).status_code, (403, 404))

    def test_close_recover_edit(self):
        self.login(self.owner)
        self.post_item(report_type="lost", hidden_detail="")
        item = Item.objects.get()
        self.assertEqual(self.client.get(reverse("item_edit", args=[item.pk])).status_code, 200)
        r = self.client.post(reverse("item_edit", args=[item.pk]), {
            "title": "Black wallet v2", "category_id": self.cat.pk, "location_id": self.loc.pk,
            "incident_date": str(timezone.localdate()), "description": "Edited text", "form_token": ""}, follow=True)
        self.client.post(reverse("item_recovered", args=[item.pk]), follow=True)
        item.refresh_from_db(); self.assertEqual(item.item_status, "recovered")

    def test_admin_actions(self):
        self.login(self.admin)
        r = self.client.post(reverse("admin_user_suspend", args=[self.owner.pk]),
                             {"reason": "spam", "days": "7"}, follow=True)
        self.owner.refresh_from_db(); self.assertTrue(self.owner.is_suspended)
        self.client.post(reverse("admin_user_reactivate", args=[self.owner.pk]), follow=True)
        self.owner.refresh_from_db(); self.assertFalse(self.owner.is_suspended)
        self.client.post(reverse("admin_user_role", args=[self.owner.pk]), {"role": "custodian"}, follow=True)
        self.owner.refresh_from_db(); self.assertEqual(self.owner.role, "custodian")
        self.client.post(reverse("admin_lookup_add", args=["categories"]), {"name": "Umbrellas"}, follow=True)
        self.assertTrue(Category.objects.filter(name="Umbrellas").exists())
        self.assertContains(self.client.get(reverse("admin_lookups")), "Umbrellas")
        r = self.client.post(reverse("admin_staff_new"), {
            "full_name": "New Cust", "email": "nc@pucit.edu.pk", "password": PW, "password_confirm": PW}, follow=True)
        self.assertTrue(User.objects.filter(university_email="nc@pucit.edu.pk", role="custodian").exists())
        self.assertEqual(self.client.get(reverse("admin_users_list") + "?q=owner&role=student").status_code, 200)

    def test_search_filters(self):
        self.login(self.finder); self.post_item()
        for q in ("?q=black+wallet", "?type=found", "?type=lost", f"?category_id={self.cat.pk}&status=open",
                  "?date_from=2020-01-01&date_to=2030-01-01", "?page=9"):
            self.assertEqual(self.client.get(reverse("items_search") + q).status_code, 200, q)
