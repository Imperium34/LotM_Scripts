import pytest

import on_isaret
import sonra as S


def _madde(k, ek="", kutu="[ ] kabul   [ ] ret   [ ] hep"):
    return f"### K{k} · ¶3 · KARAR · sadakat A\n✗ eski {k}\n✓ yeni {k}\nNeden: n\n{ek}{kutu}\n"


METIN = "\n## Karar\n\n" + "\n".join([_madde(1), _madde(2, kutu="[ ] kabul   [x] ret   [ ] hep"), _madde(3, "Dikkat: bozuk\n"), _madde(4)])


def test_yalniz_istenen_madde():
    s = {d["k"]: d for d in S.inceleme_oku(on_isaret.isaretle(METIN, [4], [1]))}
    assert s[4]["kabul"] and s[4]["on"]
    assert s[1]["ret"] and s[1]["on"] and not s[1]["kabul"]
    assert s[2]["ret"] and not s[2]["kabul"]


@pytest.mark.parametrize("k", [2, 3, 9])
def test_isaretli_dikkatli_ya_da_olmayan_maddede_durur(k):
    with pytest.raises(ValueError):
        on_isaret.isaretle(METIN, [1, k])
