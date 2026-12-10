"""Every policy has a distinct short tag, so a spectated username identifies the policy."""

from teamfinder import battle, names


def test_policy_tags_are_unique_and_short():
    tags = {k: names.policy_tag(k) for k in battle.POLICIES}
    assert len(set(tags.values())) == len(tags), {t: [k for k, v in tags.items() if v == t] for t in set(tags.values())}
    assert all(1 <= len(t) <= 4 for t in tags.values())
    assert all(k in names.POLICY_TAGS for k in battle.POLICIES), "give new policies an explicit tag"
