"""Chi tieu kenh: bot tu giao viec cho chu de con thieu (muse_team.quota_*)."""
import json
import time

import muse_team as mt


def conf(tmp_path, per_day=2):
    p = tmp_path / "q.json"
    p.write_text(json.dumps({"per_day": per_day, "topics": {
        "Muse8": [{"topic": "A", "channel": "YT a", "kind": "longtieng", "brief": "x"},
                  {"topic": "B", "channel": "TT b", "kind": "longtieng", "brief": "y"}],
        "Muse4": [{"topic": "C", "channel": "FB c", "kind": "video", "brief": "z"},
                  {"topic": "", "kind": "video"}, {"topic": "D", "kind": "lol"}]}}), encoding="utf-8")
    return mt.quota_config(p)


def task(tid, to, status, quota="", kind="longtieng", created=None):
    return {"id": tid, "to": to, "status": status, "quota": quota, "kind": kind, "text": "",
            "created": created or time.time()}


def test_file_loi_hoac_muc_sai_bi_bo(tmp_path):
    c = conf(tmp_path)
    assert [i["topic"] for i in c["topics"]["Muse4"]] == ["C"]
    assert mt.quota_config(tmp_path / "khong_co.json") == {"per_day": 0, "topics": {}}


def test_chon_chu_de_thieu_nhieu_nhat(tmp_path):
    c = conf(tmp_path)
    tasks = {"T1": task("T1", "Muse8", "dat", "A")}
    item, nth = mt.quota_pick(c, tasks, "Muse8", mt.worker_load(tasks))
    assert item["topic"] == "B" and nth == 1
    assert '"topic": "B"' in mt.quota_text(item, nth, c["per_day"])


def test_viec_bo_hoac_hom_qua_khong_tinh(tmp_path):
    c = conf(tmp_path, per_day=1)
    tasks = {"T1": task("T1", "Muse8", "bo", "A"),
             "T2": task("T2", "Muse8", "dat", "B", created=time.time() - 2 * 86400)}
    assert mt.quota_counts(tasks) == {}
    assert mt.quota_pick(c, tasks, "Muse8", mt.worker_load(tasks))[0]["topic"] == "A"


def test_mot_viec_chi_tieu_mo_va_can_cho_trong(tmp_path):
    c = conf(tmp_path)
    open_q = {"T1": task("T1", "Muse8", "lam", "A")}
    assert mt.quota_pick(c, open_q, "Muse8", mt.worker_load(open_q)) is None
    # cho long tieng dang bi viec khac (chu giao) giu -> khong giao
    busy = {"T2": task("T2", "Muse8", "bao")}
    assert mt.quota_pick(c, busy, "Muse8", mt.worker_load(busy)) is None
    # Muse4 lam video: cho video trong thi van giao du cho long tieng ban
    busy4 = {"T3": task("T3", "Muse4", "lam")}
    assert mt.quota_pick(c, busy4, "Muse4", mt.worker_load(busy4))[0]["topic"] == "C"


def test_du_chi_tieu_thi_dung(tmp_path):
    c = conf(tmp_path, per_day=1)
    tasks = {"T1": task("T1", "Muse8", "dat", "A"), "T2": task("T2", "Muse8", "dat", "B")}
    assert mt.quota_pick(c, tasks, "Muse8", mt.worker_load(tasks)) is None
    assert mt.quota_pick(c, {}, "Muse9", {}) is None
