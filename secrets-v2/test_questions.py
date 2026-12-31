import unittest, random
from question_bank import CATALOG, MODES, pool, build_deck, replacement, clean_history, localize

class QuestionTests(unittest.TestCase):
    def test_catalog_translated_and_unique(self):
        for mode in MODES:
            cards=pool(mode)
            self.assertGreaterEqual(len(cards),140)
            self.assertEqual(len(cards),len({c["id"] for c in cards}))
        for c in CATALOG:
            self.assertEqual(set(c["languages"]),{"fr","en","es"})
            self.assertTrue(all(len(x["options"])==4 and x["question"] for x in c["languages"].values()))

    def test_seventeen_games_without_repetition(self):
        for mode in MODES:
            history=[]
            for seed in range(17):
                deck=build_deck(mode,[history,history],8,random.Random(seed))
                ids=[c["id"] for c in deck]
                self.assertEqual(len(ids),8)
                self.assertEqual(len(ids),len(set(ids)))
                self.assertFalse(set(ids)&set(history))
                history.extend(ids)
            self.assertEqual(len(history),136)

    def test_new_unseen_decks_span_topics(self):
        for mode in MODES:
            cards=build_deck(mode,[],8,random.Random(42))
            topics={c.get("category","intimacy" if c.get("heat",1)>1 else "classic") for c in cards}
            self.assertGreaterEqual(len(topics),6)

    def test_shared_cards_have_identical_content_and_history(self):
        couple={c["id"]:c for c in pool("couple")}
        friends={c["id"]:c for c in pool("friends")}
        shared=set(couple)&set(friends)
        self.assertGreaterEqual(len(shared),48)
        for qid in shared:
            self.assertEqual(couple[qid]["languages"],friends[qid]["languages"])
        deck=build_deck("friends",[list(shared),[]],8,random.Random(2))
        self.assertFalse({c["id"] for c in deck}&shared)

    def test_new_cards_are_localized_and_have_distinct_options(self):
        distinct={}
        for c in CATALOG:
            if "category" not in c:
                continue
            distinct[c["id"]]=c
            for lang in ("fr","en","es"):
                loc=localize(c,lang)
                self.assertEqual(len(loc["options"]),4)
                self.assertEqual(len(set(loc["options"])),4)
                self.assertTrue(loc["question"].endswith("?"))
        self.assertEqual(len(distinct),128)

    def test_exhaustion_and_two_players(self):
        cards=pool("friends"); a=[c["id"] for c in cards[:5]]; b=[c["id"] for c in cards[5:10]]
        deck=build_deck("friends",[a,b],8,random.Random(1))
        self.assertFalse(set(c["id"] for c in deck)&set(a+b))
        full=[c["id"] for c in cards]
        fallback=build_deck("friends",[full,full],8,random.Random(1))
        self.assertEqual(len(fallback),8);self.assertEqual(len(set(c["id"] for c in fallback)),8)

    def test_replacement_never_repeats_room_cards(self):
        deck=build_deck("friends",[],8,random.Random(3))
        viewed={deck[0]["id"]}
        for _ in range(8):
            new=replacement("friends",deck,0,[list(viewed)],viewed,random.Random(3))
            self.assertIsNotNone(new)
            self.assertNotIn(new["id"],viewed)
            self.assertNotIn(new["id"],set(c["id"] for c in deck))
            deck[0]=new;viewed.add(new["id"])

    def test_premium_separated_and_no_repeat(self):
        for mode,variants in (("couple",["mixed"]),("friends",["mixed","men","women"])):
            free={c["id"] for c in pool(mode)}
            for variant in variants:
                paid={c["id"] for c in pool(mode,premium=True,variant=variant)}
                self.assertEqual(len(paid),27)
                self.assertFalse(free&paid)
                history=[]
                for seed in range(3):
                    deck=build_deck(mode,[history],8,random.Random(seed),premium=True,variant=variant)
                    ids=[c["id"] for c in deck]
                    self.assertEqual(len(ids),8)
                    self.assertFalse(set(ids)&set(history))
                    self.assertTrue(set(ids)<=paid)
                    history.extend(ids)

    def test_history_untrusted_input(self):
        known=pool("couple")[0]["id"]
        self.assertEqual(clean_history([{},42,"nonexistent",known,known]),[known])
        self.assertEqual(clean_history(None),[])

if __name__=="__main__": unittest.main()
