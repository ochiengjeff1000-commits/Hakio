from django.core.management.base import BaseCommand, CommandError

from apps.ai import services as svc
from apps.ai.models import TranslationBundle
from apps.common.countries import LANGUAGE_CODES


class Command(BaseCommand):
    help = "Pre-generate machine translations of the UI for languages (e.g. --lang yo ig zu, or --all). Review them in the admin afterwards."

    def add_arguments(self, parser):
        parser.add_argument("--lang", nargs="*", default=[])
        parser.add_argument("--all", action="store_true")
        parser.add_argument("--force", action="store_true")

    def handle(self, *args, lang, all, force, **opts):
        langs = sorted(LANGUAGE_CODES - {"en"}) if all else lang
        if not langs:
            raise CommandError("Give --lang xx yy or --all.")
        for code in langs:
            if code not in LANGUAGE_CODES:
                self.stderr.write(f"skip {code}: unknown")
                continue
            existing = TranslationBundle.objects.filter(language=code).first()
            if existing and not force:
                missing = {k for k in svc.english_catalog() if k not in existing.strings}
                if not missing:
                    self.stdout.write(f"{code}: up to date (use --force to redo)")
                    continue
                existing.strings = {**existing.strings, **svc.translate_bundle(code, only=missing)}
                existing.source_hash = svc.catalog_hash()
                existing.save()
                self.stdout.write(self.style.SUCCESS(f"{code}: added {len(missing)} new strings"))
                continue
            strings = svc.translate_bundle(code)
            TranslationBundle.objects.update_or_create(language=code, defaults={"strings": strings, "source_hash": svc.catalog_hash(), "reviewed": False})
            self.stdout.write(self.style.SUCCESS(f"{code}: {len(strings)} strings"))
