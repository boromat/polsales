"""The masking contract with the real polanon (skipped when it is not installed).

polanon is a regular dependency, so CI runs these on every push. All data is fictional:
the NIP and the IBAN have valid checksums but belong to no one (IBAN bank code 9999 does not exist).
"""

from __future__ import annotations

import json
import re

import pytest

pytest.importorskip("polanon")

from app.ai import assistant, privacy  # noqa: E402
from app.services import email_parser_ai  # noqa: E402
from tests.test_privacy import FakeClient, _events, _resp, _text, _tool  # noqa: E402

TEXT = (
    "Klient Anna Testowa (anna.testowa@orlik.example, tel. 500 000 001) z firmy z NIP 1234563218 "
    "prosi o fakturę na konto PL20 9999 0000 0000 0000 0000 0001."
)
REAL_VALUES = [
    "Anna Testowa",
    "anna.testowa@orlik.example",
    "500 000 001",
    "1234563218",
    "9999 0000 0000 0000 0000 0001",
]


def test_polanon_masks_polish_pii_and_restores_it():
    m = privacy.polanon_masker()
    masked = m.mask(TEXT)
    for value in REAL_VALUES:
        assert value not in masked
    assert privacy.TOKEN_RE.search(masked)
    assert m.restore(masked) == TEXT


def test_polanon_keeps_tokens_consistent_within_a_request():
    m = privacy.polanon_masker()
    first = set(privacy.TOKEN_RE.findall(m.mask("Spotkanie: Anna Testowa, piątek.")))
    second = set(privacy.TOKEN_RE.findall(m.mask("Anna Testowa potwierdziła spotkanie.")))
    assert first and second
    assert first & second, "the same person should get the same token"


def test_known_client_names_and_nips_are_always_masked():
    """A tool result field holds just the company name, with no legal form and no context.
    polanon's rules cannot tell it is sensitive, so the panel passes its clients as known terms."""
    m = privacy.polanon_masker(terms=["Klub Sportowy Orlik", "1234563218"])
    data = m.mask_data({"company": "Klub Sportowy Orlik", "nip": "1234563218", "orders": 3})
    dumped = json.dumps(data, ensure_ascii=False)
    assert "Orlik" not in dumped and "1234563218" not in dumped and '"orders": 3' in dumped
    assert m.restore_data(data) == {"company": "Klub Sportowy Orlik", "nip": "1234563218", "orders": 3}
    assert "Orlik" not in m.mask("Czy Klub Sportowy Orlik zapłacił?")


def test_client_named_like_a_public_brand_is_still_masked():
    """polanon leaves well-known names (e.g. Allegro) unmasked; a client of the shop must not be."""
    m = privacy.polanon_masker(terms=["Allegro Sport Team"])
    assert "Allegro" not in m.mask("Zaległa faktura: Allegro Sport Team, termin piątek.")


def test_full_assistant_loop_with_polanon(monkeypatch, conversation, ro_session):
    db, conv = conversation
    seen = []

    def fake_tool(session, name, args):
        seen.append(args)
        return {"company": "Klub Sportowy Orlik", "contact_email": "anna.testowa@orlik.example"}

    monkeypatch.setattr(assistant, "execute_tool", fake_tool)

    class TokenEchoClient(FakeClient):
        """Builds each answer from the tokens it received - just like a real model quotes them."""

        def stream(self, **kwargs):
            last = json.dumps(kwargs["messages"][-1], ensure_ascii=False)
            tokens = privacy.TOKEN_RE.findall(last)
            if not self.requests:  # 1st call: look the company up by the NIP token
                nip = next(t for t in tokens if t.startswith("<NIP_"))
                self.turns.append((_resp([_tool("company_profile", {"nip": nip})], "tool_use"), []))
            else:  # 2nd call: quote the e-mail token from the tool result
                mail = next(t for t in tokens if t.startswith("<EMAIL_"))
                self.turns.append((_resp([_text(f"Kontakt: {mail}")]), ["Kontakt: ", mail[:4], mail[4:]]))
            return super().stream(**kwargs)

    client = TokenEchoClient()
    events = _events(
        list(
            assistant.run_stream(
                db,
                conv,
                "Pokaż firmę z NIP 1234563218",
                None,
                tool_db=ro_session,
                client=client,
                masker_factory=lambda _db: privacy.polanon_masker(terms=["Klub Sportowy Orlik", "1234563218"]),
            )
        )
    )

    sent = client.sent_text()
    for value in ("Klub Sportowy Orlik", "1234563218", "anna.testowa@orlik.example"):
        assert value not in sent, f"{value!r} leaked to the model"
    assert seen == [{"nip": "1234563218"}]
    shown = "".join(d["text"] for e, d in events if e == "text_delta")
    assert shown == "Kontakt: anna.testowa@orlik.example"


def test_email_parser_with_polanon(monkeypatch):
    captured = {}

    def fake_structured(client, *, model, system, user, schema, max_tokens):
        captured["user"] = user
        tokens = privacy.TOKEN_RE.findall(user)
        nip = next(t for t in tokens if t.startswith("<NIP_"))
        mail = next(t for t in tokens if t.startswith("<EMAIL_"))
        return {
            "is_order": True,
            "confidence": 0.9,
            "order_type": "zamowienie",
            "products": [],
            "customer": {
                "company_name": None,
                "contact_person": None,
                "email": mail,
                "phone": None,
                "nip": nip,
                "delivery_address": None,
            },
            "attribution": None,
            "notes": None,
            "ambiguities": [],
        }

    monkeypatch.setattr(email_parser_ai, "is_available", lambda: True)
    monkeypatch.setattr(email_parser_ai, "build_client", lambda: object())
    monkeypatch.setattr(email_parser_ai, "structured_json", fake_structured)
    data = email_parser_ai.parse_free_text(
        subject="Zamówienie",
        from_addr="anna.testowa@orlik.example",
        from_name="Anna Testowa",
        body_text="Proszę o 20 piłek. NIP 1234563218. Kontakt: anna.testowa@orlik.example",
        when="2026-11-09",
        masker=privacy.polanon_masker(),
    )
    assert "1234563218" not in captured["user"] and "anna.testowa@orlik.example" not in captured["user"]
    assert data["customer"]["nip"] == "1234563218"
    assert data["customer"]["email"] == "anna.testowa@orlik.example"


def test_company_named_without_legal_form_in_the_question_is_masked():
    """The database has "Siłownia Testowa Sp. z o.o.", the owner types just "Siłownia Testowa".
    polanon (0.4.2) finds a listed company without its legal form when two words or more are left."""

    from app.services.privacy_settings import known_terms
    from tests.test_privacy import _FakeDB

    m = privacy.polanon_masker(terms=known_terms(_FakeDB(companies=[("Siłownia Testowa Sp. z o.o.", "1112223332")])))
    masked = m.mask("Jak idzie współpraca z Siłownia Testowa (NIP 111-222-33-32)?")
    assert "Siłownia" not in masked and "111-222-33-32" not in masked
    assert m.restore(masked) == "Jak idzie współpraca z Siłownia Testowa (NIP 111-222-33-32)?"


def test_a_one_word_company_name_without_legal_form_is_masked():
    """polanon leaves one word alone, "Budex" for "Budex Sp. z o.o.", unmasked on purpose; the
    panel lists it as a known term of its own, so a client of the shop named so is masked."""
    from app.services.privacy_settings import known_terms
    from tests.test_privacy import _FakeDB

    m = privacy.polanon_masker(terms=known_terms(_FakeDB(companies=[("Budex Sp. z o.o.", None)])))
    assert "Budex" not in m.mask("Zamówienie od Budex: 20 piłek.")
    assert "Budex" not in json.dumps(m.mask_data({"company": "Budex"}), ensure_ascii=False)


@pytest.mark.parametrize("stored", ["1234567890", "123-456-78-90"])
def test_a_known_number_is_masked_however_its_digits_are_grouped(stored):
    """The database holds a NIP as typed, here with no valid checksum, so the NIP rule does not
    read it; polanon (0.4.2) finds a listed number of nine digits or more however it is grouped."""
    m = privacy.polanon_masker(terms=[stored])
    masked = m.mask("Faktura na 123-456-78-90, przelew od 1234567890, w mailu 123 45 67 890.")
    assert not re.search(r"\d", privacy.TOKEN_RE.sub("", masked)), masked
    assert m.restore(masked) == "Faktura na 123-456-78-90, przelew od 1234567890, w mailu 123 45 67 890."


def test_a_name_recognised_later_in_the_history_is_masked_in_the_earlier_messages():
    """A surname alone says nothing to the rules; once a later message names the person in full,
    polanon masks the earlier mention too, before anything of the history goes out."""
    m = privacy.polanon_masker()
    masked = m.mask_messages(
        [
            {"role": "user", "content": [{"type": "text", "text": "Czy Kowalczyk dzwonił w sprawie piłek?"}]},
            {"role": "assistant", "content": [{"type": "text", "text": "Nie mam takiej informacji."}]},
            {"role": "user", "content": [{"type": "text", "text": "Pan Adam Kowalczyk prosi o fakturę."}]},
        ]
    )
    assert "Kowalczyk" not in json.dumps(masked, ensure_ascii=False)


def test_a_stale_token_after_this_requests_token_is_not_restored_as_its_value():
    """polanon reads a token its mapping holds as text masked before; PolSales' history is stored
    with real values, so an old <FIRMA_1> is defused and never shown as this request's client."""
    m = privacy.polanon_masker()
    masked = m.mask_messages(
        [
            {"role": "user", "content": "Ile kupił Klub Sportowy Orlik Sp. z o.o.?"},
            {"role": "assistant", "content": [{"type": "text", "text": "Stara odpowiedź: <FIRMA_1> zapłacił."}]},
        ]
    )
    assert masked[0]["content"] == "Ile kupił <FIRMA_1>?"
    old = masked[1]["content"][0]["text"]
    assert old == "Stara odpowiedź: [FIRMA_1] zapłacił."
    assert m.restore(old) == old


def test_prospect_from_a_draft_is_masked_in_a_tool_result():
    """get_pending_drafts returns the name of a first-time customer that is not a company row yet."""
    from app.services.privacy_settings import known_terms
    from tests.test_privacy import _FakeDB

    terms = known_terms(_FakeDB(drafts=[("Demo Klub Biegowy Przykład", "Piotr Przykładowy")]))
    m = privacy.polanon_masker(terms=terms)
    dumped = json.dumps(
        m.mask_data({"drafts": [{"company_name": "Demo Klub Biegowy Przykład", "contact_name": "Piotr Przykładowy"}]}),
        ensure_ascii=False,
    )
    assert "Biegowy" not in dumped and "Przykładowy" not in dumped


def test_a_person_named_again_in_another_case_comes_back_declined():
    """polanon 0.4 masks the second mention as <OSOBA_1:celownik>; the answer shows the name."""
    m = privacy.polanon_masker()
    assert m.mask("Jan Testowski zamówił dziesięć piłek.") == "<OSOBA_1> zamówił dziesięć piłek."
    masked = m.mask("Wyślij Janowi Testowskiemu fakturę.")
    assert masked == "Wyślij <OSOBA_1:celownik> fakturę."
    assert m.restore(masked) == "Wyślij Janowi Testowskiemu fakturę."
    assert m.restore_data({"contact": "<OSOBA_1:celownik>"}) == {"contact": "Jan Testowski"}
    assert m.unknown_tokens(masked) == []


@pytest.mark.parametrize(
    ("text", "name"),
    [
        (r"Rozmowa:\r\nKatarzyna Testowska prosi o ofertę.", "Katarzyna Testowska"),
        (r"Kontakt:\tJan Testowski, tel. 500 000 001", "Jan Testowski"),
    ],
    ids=["line-break", "tab"],
)
def test_a_name_after_an_escape_written_out_is_masked(text, name):
    """A line break or a tab written out as a backslash and a letter (a pasted JSON or log, a note
    imported so, a mail from a form that writes its escapes) hid the name after it from polanon's
    rules before 0.4.4, and the name went to the model whole."""
    m = privacy.polanon_masker()
    masked = m.mask(text)
    data = m.mask_data({"notatka": text})
    for word in name.split():
        assert word not in masked and word not in json.dumps(data, ensure_ascii=False)
    assert m.restore(masked) == text
    assert m.restore_data(data) == {"notatka": text}


def test_a_surname_after_a_tokens_colon_in_the_history_is_masked_with_ner():
    """PolSales masks with plain_input, which writes a stored <OSOBA_4:Kubiak> as [OSOBA_4:Kubiak];
    before polanon 0.4.7 the spaCy model read that as one word, and the surname went to the model
    with every request of the conversation. The rules alone find no surname on its own."""
    pytest.importorskip("pl_core_news_md")
    m = privacy.polanon_masker(with_ner=True)
    masked = m.mask_messages(
        [
            {"role": "user", "content": "Kto dzwonił wczoraj?"},
            {"role": "assistant", "content": [{"type": "text", "text": "Dzwonił <OSOBA_4:Kubiak> w sprawie piłek."}]},
            {"role": "user", "content": [{"type": "text", "text": "Przygotuj dla niego ofertę."}]},
        ]
    )
    assert "Kubiak" not in json.dumps(masked, ensure_ascii=False)
    old = masked[1]["content"][0]["text"]
    assert old == "Dzwonił [OSOBA_4:<OSOBA_1>] w sprawie piłek."
    assert m.restore(old) == "Dzwonił [OSOBA_4:Kubiak] w sprawie piłek."


def test_the_token_shape_is_polanons():
    """privacy.TOKEN_RE mirrors polanon's CASED_TOKEN_PATTERN without importing polanon on load."""
    from polanon.policy import CASED_TOKEN_PATTERN

    samples = ["<OSOBA_1>", "<OSOBA_1:celownik>", "<KOD_POCZTOWY_12>", "<OSOBA_3:wołacz>", "<OSOBA_1:>", "<OSOBA_1: x>"]
    for sample in samples:
        assert bool(privacy.TOKEN_RE.fullmatch(sample)) == bool(re.fullmatch(CASED_TOKEN_PATTERN, sample)), sample
