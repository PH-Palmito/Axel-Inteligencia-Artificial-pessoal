import unittest
from unittest.mock import patch

from core.router import route
from core.router_music import detect_music_command


class MusicConversationFollowupTests(unittest.TestCase):
    def setUp(self):
        self.turns = [
            {"role": "user", "text": "to querendo ouvir uma musica pode escolher para mim?"},
            {"role": "assistant", "text": 'Desta vez, recomendo colocar "Dreams" do Fleetwood Mac para curtir uma vibe bem tranquila e relaxante.'},
        ]
        mocked = patch("core.router_music.recent_turns", side_effect=lambda **_: list(self.turns))
        mocked.start()
        self.addCleanup(mocked.stop)

    def test_reported_exchange_resolves_title_and_artist_in_full_router(self):
        self.turns.append({"role": "user", "text": "pode tocar"})
        result = route("pode tocar")
        self.assertEqual(result, {"intent": "browser_search_music", "target": {
            "service": "spotify", "query": "Dreams Fleetwood Mac",
        }})

    def test_choose_and_play_request_executes_instead_of_only_recommending(self):
        for phrase in (
            "entendi vc pode tocar uma musica para mim? pode escolher",
            "vc pode tocar uma musica para mim?",
            "pode tocar uma musica? pode escolher",
            "to querendo ouvir uma musica pode escolher para mim?",
            "coloca uma musica a sua escolha",
        ):
            with self.subTest(phrase=phrase):
                self.assertEqual(route(phrase), {"intent": "browser_surprise_music", "target": {"service": "spotify"}})

    def test_named_artist_is_not_replaced_by_random_selection(self):
        self.assertEqual(route("pode tocar uma musica do Fleetwood Mac")["target"]["query"], "fleetwood mac")

    def test_followups_preserve_explicit_service(self):
        for phrase in ("toca essa", "pode tocar?", "toque ela", "pode colocar essa musica"):
            with self.subTest(phrase=phrase):
                self.assertEqual(detect_music_command(phrase)["target"]["query"], "Dreams Fleetwood Mac")
        self.assertEqual(detect_music_command("pode tocar no youtube")["target"]["service"], "youtube")

    def test_references_to_recommended_music_are_not_literal_searches(self):
        for phrase in (
            "pode tocar a musica que voce sugeriu", "toca que voce sugeriu",
            "pode tocar a que vc recomendou", "coloque a musica sugerida",
            "toca aquela que voce indicou", "vc pode tocar a musica que voce escolheu no spotify",
        ):
            with self.subTest(phrase=phrase):
                self.assertEqual(route(phrase)["target"]["query"], "Dreams Fleetwood Mac")

    def test_retry_after_failed_playback_keeps_original_recommendation(self):
        self.turns.extend([
            {"role": "user", "text": "pode tocar"},
            {"role": "assistant", "text": "Certo. Abrindo a busca por tocar no Spotify."},
            {"role": "user", "text": "pode tocar a musica que voce sugeriu"},
        ])
        result = route("pode tocar a musica que voce sugeriu")
        self.assertEqual(result["target"]["query"], "Dreams Fleetwood Mac")

    def test_missing_recommendation_asks_instead_of_searching_reference(self):
        self.turns.clear()
        self.assertEqual(route("pode tocar a musica que voce sugeriu")["intent"], "respond")

    def test_without_context_play_is_not_a_search_for_a_verb(self):
        self.turns.clear()
        self.assertEqual(route("pode tocar"), {"intent": "action_tool_execute", "target": {
            "name": "media_play", "arguments": {},
        }})

    def test_does_not_reuse_suggestion_after_topic_changes(self):
        self.turns.extend([
            {"role": "user", "text": "como funciona TCP?"},
            {"role": "assistant", "text": "TCP e um protocolo de transporte."},
        ])
        self.assertEqual(detect_music_command("toca essa")["intent"], "respond")

    def test_does_not_treat_book_title_as_music_or_guess_between_two_songs(self):
        self.turns[0]["text"] = "recomende um livro"
        self.assertEqual(detect_music_command("toca essa")["intent"], "respond")
        self.turns[0]["text"] = "recomende uma musica"
        self.turns[1]["text"] = 'Escolha "Dreams" ou "The Chain" do Fleetwood Mac.'
        self.assertEqual(detect_music_command("toca essa")["intent"], "respond")

    def test_explicit_song_still_overrides_suggestion(self):
        self.assertEqual(detect_music_command("pode tocar back in black")["target"]["query"], "back in black")


if __name__ == "__main__":
    unittest.main()
