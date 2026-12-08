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
            if TranslationBundle.objects.filter(language=code).exists() and not force:
                self.stdout.write(f"{code}: exists (use --force)")
                continue
            strings = svc.translate_bundle(code)
            TranslationBundle.objects.update_or_create(language=code, defaults={"strings": strings, "source_hash": svc.catalog_hash(), "reviewed": False})
            self.stdout.write(self.style.SUCCESS(f"{code}: {len(strings)} strings"))
