"""Verwaltungsbefehle.

    python -m app.cli create-admin --email admin@example.com
    python -m app.cli seed-demo
"""

import argparse
import getpass
import sys
from datetime import date, timedelta

from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models import (
    Application,
    ApplicationIssue,
    ApplicationSource,
    ApplicationTag,
    ApplicationVersion,
    Role,
    Tenant,
    TenantUser,
    User,
    VersionPackaging,
)
from app.services.bootstrap import ensure_roles


def create_admin(email: str, name: str, password: str | None) -> None:
    password = password or getpass.getpass("Passwort (min. 12 Zeichen): ")
    if len(password) < 12:
        sys.exit("Passwort zu kurz.")
    with SessionLocal() as db:
        ensure_roles(db)
        user = db.scalar(select(User).where(User.email == email.lower()))
        if user:
            user.is_platform_admin = True
            user.is_active = True
            user.password_hash = hash_password(password)
            user.failed_login_count = 0
            user.locked_until = None
            print(f"Benutzer {email} ist jetzt Platform Administrator, Passwort gesetzt.")
        else:
            db.add(User(email=email.lower(), display_name=name, password_hash=hash_password(password),
                        is_platform_admin=True))
            print(f"Platform Administrator {email} angelegt.")
        db.commit()


DEMO_PASSWORD = "Demo-Passwort-2026"


def seed_demo() -> None:
    """Zwei Demo-Mandanten mit Benutzern und Beispielapplikationen."""
    with SessionLocal() as db:
        ensure_roles(db)
        if db.scalar(select(Tenant).where(Tenant.customer_code == "DEMO-A")):
            print("Demo-Daten existieren bereits.")
            return
        roles = {r.code: r for r in db.scalars(select(Role))}

        def user(email: str, name: str, platform: bool = False) -> User:
            u = db.scalar(select(User).where(User.email == email))
            if u is None:
                u = User(email=email, display_name=name, password_hash=hash_password(DEMO_PASSWORD),
                         is_platform_admin=platform)
                db.add(u)
                db.flush()
            return u

        user("platform@demo.local", "Platform Admin", platform=True)
        for code, name in (("DEMO-A", "Contoso AG"), ("DEMO-B", "Fabrikam GmbH")):
            t = Tenant(name=name, customer_code=code, description=f"Demo-Mandant {name}",
                       contact_name="IT-Service", contact_email=f"it@{code.lower()}.local",
                       settings={"categories": ["Office", "Browser", "Tools", "Runtime"], "eos_warning_days": 90})
            db.add(t)
            db.flush()
            slug = code.lower()
            admin = user(f"admin@{slug}.local", f"Admin {name}")
            mgr = user(f"paketierer@{slug}.local", f"Paketierer {name}")
            ro = user(f"leser@{slug}.local", f"Leser {name}")
            for u, r in ((admin, "tenant_admin"), (mgr, "app_manager"), (ro, "read_only")):
                db.add(TenantUser(tenant_id=t.id, user_id=u.id, role_id=roles[r].id))

            reader = Application(tenant_id=t.id, name="Acrobat Reader", vendor="Adobe", category="Office",
                                 owner_user_id=mgr.id, platform="windows", architecture="x64", status="released",
                                 vendor_website="https://www.adobe.com/acrobat/pdf-reader.html",
                                 download_website="https://get.adobe.com/reader/enterprise/",
                                 internal_download_path=rf"\\fs01\software\{slug}\adobe\reader",
                                 description="PDF-Viewer für alle Arbeitsplätze.", created_by=admin.id)
            reader.tags = [ApplicationTag(tenant_id=t.id, name="pdf")]
            zip7 = Application(tenant_id=t.id, name="7-Zip", vendor="Igor Pavlov", category="Tools",
                               platform="windows", architecture="x64", status="released",
                               vendor_website="https://www.7-zip.org", created_by=admin.id)
            db.add_all([reader, zip7])
            db.flush()
            for ver, st, eos in (("24.002", "deprecated", date.today() + timedelta(days=30)),
                                 ("25.001", "released", None)):
                v = ApplicationVersion(
                    tenant_id=t.id, application_id=reader.id, version=ver, status=st, installer_type="exe",
                    installer_file_name=f"AcroRdrDCx64{ver.replace('.', '')}_de_DE.exe",
                    install_command='setup.exe /sAll /rs /msi EULA_ACCEPT=YES DISABLEDESKTOPSHORTCUT=1',
                    silent_install_parameters="/sAll /rs", uninstall_command=(
                        "msiexec.exe /x {AC76BA86-1031-1033-7760-BC15014EA700} /qn"),
                    reboot_behavior="may_require", end_of_support_date=eos, packager_user_id=mgr.id,
                    exit_codes=[{"code": 0, "type": "success", "description": "Erfolgreich"},
                                {"code": 3010, "type": "soft_reboot", "description": "Neustart erforderlich"}],
                )
                db.add(v)
                db.flush()
                db.add(VersionPackaging(
                    tenant_id=t.id, version_id=v.id, packaging_method="psadt", psadt_version="4.1.0",
                    package_install_command="Invoke-AppDeployToolkit.exe -DeploymentType Install -DeployMode Silent",
                    package_uninstall_command="Invoke-AppDeployToolkit.exe -DeploymentType Uninstall -DeployMode Silent",
                    detection_method="registry",
                    detection_rules=[{"type": "registry", "hive": "HKLM",
                                      "key": r"SOFTWARE\Adobe\Acrobat Reader\DC\Installer",
                                      "value_name": "ProductVersion", "check": "version",
                                      "operator": "greater_equal", "value": ver, "is_64bit": True}],
                    requirements={"os_min_version": "10.0.19045", "architectures": ["x64"],
                                  "min_disk_space_mb": 1500},
                    mecm_deployment_type="script", mecm_install_behavior="system",
                    mecm_logon_requirement="whether_or_not", mecm_user_interaction="hidden",
                    mecm_max_runtime_minutes=60, intune_install_context="system",
                    intune_restart_behavior="based_on_return_code", intune_assignment_profiles=["Alle Clients"],
                ))
                db.add(ApplicationSource(tenant_id=t.id, version_id=v.id, label="Hersteller-Download",
                                         source_type="vendor_download", purpose="vendor_original",
                                         location="https://get.adobe.com/reader/enterprise/", availability="available"))
                db.add(ApplicationSource(tenant_id=t.id, version_id=v.id, label="Paketierungsablage",
                                         source_type="smb", purpose="packaging_store", content_kind="package",
                                         location=rf"\\fs01\pakete\{slug}\Adobe_Reader_{ver}",
                                         availability="available"))
            db.add(ApplicationIssue(tenant_id=t.id, application_id=reader.id, is_cross_version=True,
                                    title="Erster Start zeigt Anmeldedialog", status="workaround",
                                    cause="Cloud-Funktionen standardmäßig aktiv",
                                    workaround=r"HKLM\SOFTWARE\Policies\Adobe\Acrobat Reader\DC\FeatureLockDown "
                                               "bDisableJavaScript=1 bUpdater=0 per GPO setzen",
                                    reported_on=date.today(), responsible_user_id=mgr.id))
            db.add(ApplicationVersion(tenant_id=t.id, application_id=zip7.id, version="24.09", status="testing",
                                      installer_type="msi", installer_file_name="7z2409-x64.msi",
                                      install_command='msiexec.exe /i "7z2409-x64.msi" /qn /norestart',
                                      uninstall_command='msiexec.exe /x "7z2409-x64.msi" /qn /norestart',
                                      exit_codes=[{"code": 0, "type": "success"},
                                                  {"code": 1641, "type": "hard_reboot"},
                                                  {"code": 3010, "type": "soft_reboot"}]))
        db.commit()
        print("Demo-Daten angelegt. Passwort für alle Demo-Benutzer:", DEMO_PASSWORD)
        print("Benutzer: platform@demo.local, admin@demo-a.local, paketierer@demo-a.local, leser@demo-a.local,")
        print("          admin@demo-b.local, paketierer@demo-b.local, leser@demo-b.local")


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    ca = sub.add_parser("create-admin", help="Platform Administrator anlegen oder zurücksetzen")
    ca.add_argument("--email", required=True)
    ca.add_argument("--name", default="Platform Administrator")
    ca.add_argument("--password", help="Ohne Angabe interaktive Abfrage")
    sub.add_parser("seed-demo", help="Demo-Mandanten und Beispieldaten anlegen")
    args = p.parse_args()
    if args.cmd == "create-admin":
        create_admin(args.email, args.name, args.password)
    elif args.cmd == "seed-demo":
        seed_demo()


if __name__ == "__main__":
    main()
