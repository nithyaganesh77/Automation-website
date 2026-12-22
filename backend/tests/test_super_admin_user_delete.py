import uuid

from app.core.security import create_access_token, hash_password
from app.models.all_models import Document, OrganizationMember, User


def test_super_admin_remove_user_preserves_org_data_and_blocks_unsafe_deletes(client, test_org_and_admin, db_session):
    org = test_org_and_admin["org"]
    su_user = test_org_and_admin["user"]
    su_hdr = {"Authorization": f"Bearer {test_org_and_admin['token']}"}

    # Create a target user in the same org who uploaded a document
    suffix = uuid.uuid4().hex[:6]
    target = User(
        email=f"remove_me_{suffix}@example.com",
        hashed_password=hash_password("StrongPass123!"),
        full_name="Temp Reviewer",
        is_active=True,
        is_superuser=False,
    )
    db_session.add(target)
    db_session.flush()
    db_session.add(OrganizationMember(organization_id=org.id, user_id=target.id, role="Reviewer"))
    doc = Document(
        organization_id=org.id,
        user_id=target.id,
        file_name="keep_me.pdf",
        file_path="storage/uploads/keep_me.pdf",
        file_size=500,
        mime_type="application/pdf",
        file_hash_sha256=uuid.uuid4().hex + uuid.uuid4().hex,
        status="APPROVED",
        document_type="Expense Bill",
    )
    db_session.add(doc)
    db_session.commit()

    non_su_token = create_access_token(target.id, org.id, "Reviewer")
    non_su_hdr = {"Authorization": f"Bearer {non_su_token}"}

    # 1. Non-superuser blocked (403)
    assert client.delete(f"/api/v1/admin/users/{target.id}?confirm_delete=true", headers=non_su_hdr).status_code == 403

    # 2. Missing confirm_delete=true blocked (400)
    assert client.delete(f"/api/v1/admin/users/{target.id}", headers=su_hdr).status_code == 400

    # 3. Cannot delete self (400)
    assert client.delete(f"/api/v1/admin/users/{su_user.id}?confirm_delete=true", headers=su_hdr).status_code == 400

    # 4. Super Admin permanently removes target user while preserving uploaded Document
    res = client.delete(f"/api/v1/admin/users/{target.id}?confirm_delete=true", headers=su_hdr)
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "deleted"

    assert db_session.query(User).filter(User.id == target.id).first() is None
    assert db_session.query(OrganizationMember).filter(OrganizationMember.user_id == target.id).first() is None

    db_session.refresh(doc)
    assert doc.id is not None
    assert doc.user_id is None
    assert doc.file_name == "keep_me.pdf"
