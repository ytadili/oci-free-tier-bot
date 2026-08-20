#!/usr/bin/env python3
"""Retry loop to grab an Oracle Cloud Always Free ARM (A1.Flex) instance.

Designed to be called every few minutes by cron on a small always-on VM
(e.g. a Google Cloud Always Free e2-micro). Each run tries every
availability domain once, then exits. Sends a notification on success
or on an unexpected (non-capacity) error.
"""

import os
import sys
import time
import logging
import smtplib
from email.mime.text import MIMEText
from pathlib import Path

import oci
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("oci-free-bot")


def env(name, required=True, default=None):
    val = os.environ.get(name, default)
    if required and not val:
        log.error(f"Missing required env var: {name}")
        sys.exit(1)
    return val


def build_oci_config():
    key_file = env("OCI_PRIVATE_KEY_FILE", required=False)
    if key_file:
        key_path = key_file
    else:
        key_path = "/tmp/oci_api_key.pem"
        key_content = env("OCI_PRIVATE_KEY")
        with open(key_path, "w") as f:
            f.write(key_content.replace("\\n", "\n"))
        os.chmod(key_path, 0o600)

    return {
        "user": env("OCI_USER_OCID"),
        "fingerprint": env("OCI_FINGERPRINT"),
        "tenancy": env("OCI_TENANCY_OCID"),
        "region": env("OCI_REGION"),
        "key_file": key_path,
    }


def notify(subject: str, message: str):
    email_to = env("EMAIL_TO", required=False)
    email_from = env("EMAIL_FROM", required=False)
    email_pass = env("EMAIL_APP_PASSWORD", required=False)
    if email_to and email_from and email_pass:
        try:
            msg = MIMEText(message)
            msg["Subject"] = subject
            msg["From"] = email_from
            msg["To"] = email_to
            with smtplib.SMTP("smtp.gmail.com", 587) as server:
                server.starttls()
                server.login(email_from, email_pass)
                server.sendmail(email_from, [email_to], msg.as_string())
        except Exception as e:
            log.warning(f"Email notification failed: {e}")


def is_capacity_error(e: "oci.exceptions.ServiceError") -> bool:
    msg = (e.message or "").lower()
    return e.status == 500 and ("out of capacity" in msg or "out of host capacity" in msg)


def try_launch(compute_client, ad_name, cfg):
    details = oci.core.models.LaunchInstanceDetails(
        compartment_id=cfg["compartment_id"],
        availability_domain=ad_name,
        shape=cfg["shape"],
        shape_config=oci.core.models.LaunchInstanceShapeConfigDetails(
            ocpus=cfg["ocpus"],
            memory_in_gbs=cfg["memory_gb"],
        ),
        display_name=cfg["display_name"],
        create_vnic_details=oci.core.models.CreateVnicDetails(
            subnet_id=cfg["subnet_id"],
            assign_public_ip=True,
        ),
        source_details=oci.core.models.InstanceSourceViaImageDetails(
            image_id=cfg["image_id"],
            boot_volume_size_in_gbs=cfg["boot_volume_gb"],
        ),
        metadata={"ssh_authorized_keys": cfg["ssh_public_key"]},
    )
    return compute_client.launch_instance(details)


def main():
    oci_config = build_oci_config()
    compute_client = oci.core.ComputeClient(oci_config)

    cfg = {
        "compartment_id": env("OCI_COMPARTMENT_ID"),
        "shape": env("OCI_SHAPE", required=False, default="VM.Standard.A1.Flex"),
        "ocpus": float(env("OCI_OCPUS", required=False, default="4")),
        "memory_gb": float(env("OCI_MEMORY_GB", required=False, default="24")),
        "boot_volume_gb": float(env("OCI_BOOT_VOLUME_GB", required=False, default="50")),
        "display_name": env("OCI_DISPLAY_NAME", required=False, default="free-tier-vpn"),
        "subnet_id": env("OCI_SUBNET_ID"),
        "image_id": env("OCI_IMAGE_ID"),
        "ssh_public_key": env("OCI_SSH_PUBLIC_KEY"),
    }

    ad_names = [ad.strip() for ad in env("OCI_AVAILABILITY_DOMAINS").split(",") if ad.strip()]
    ad_delay = int(env("OCI_AD_DELAY_SECONDS", required=False, default="5"))

    had_unexpected_error = False

    for ad_name in ad_names:
        log.info(f"Trying availability domain {ad_name}...")
        try:
            response = try_launch(compute_client, ad_name, cfg)
            instance = response.data
            log.info(f"SUCCESS! Instance created: {instance.id}")
            notify(
                "VM Oracle Free Tier créée !",
                f"Instance '{instance.display_name}' créée dans {ad_name}.\n"
                f"OCID: {instance.id}\n"
                f"Va sur la console OCI (Compute > Instances) pour récupérer son IP publique.",
            )
            return 0
        except oci.exceptions.ServiceError as e:
            if is_capacity_error(e):
                log.info(f"No capacity in {ad_name} ({e.status} {e.code}).")
            else:
                had_unexpected_error = True
                log.error(f"Unexpected OCI error in {ad_name}: {e.status} {e.code} {e.message}")
                notify(
                    "Bot OCI : erreur inattendue",
                    f"Erreur non liée à la capacité dans {ad_name} : {e.status} {e.code} {e.message}\n"
                    f"Le bot continue de tourner, mais vérifie la config (identifiants, OCID, quotas...).",
                )
        time.sleep(ad_delay)

    log.info("Aucune capacité disponible pour le moment sur les AD testées.")
    # "Pas de capacité" est l'état normal/attendu : on sort en succès (0) pour que
    # GitHub Actions n'affiche pas d'échec à chaque run. Seule une vraie erreur
    # inattendue (identifiants, config...) doit faire échouer le run visiblement.
    return 1 if had_unexpected_error else 0


if __name__ == "__main__":
    sys.exit(main())
