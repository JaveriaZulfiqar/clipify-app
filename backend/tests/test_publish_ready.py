from app.services import compliance


def test_no_video_blocks_publishing():
    items = compliance.check_ready(False, True, "youtube")
    assert [i["id"] for i in items] == ["no-video"] and items[0]["level"] == "block"
    assert compliance.summarise(items)["status"] == "block"


def test_a_missing_thumbnail_is_advice_not_a_blocker():
    items = compliance.check_ready(True, False, "facebook")
    assert items[0]["id"] == "thumbnail" and items[0]["level"] == "info" and "Facebook" in items[0]["detail"]
    assert compliance.summarise(items)["status"] == "pass"
    assert compliance.check_ready(True, True, "youtube")[0]["level"] == "ok"


def test_a_two_minute_video_is_fine_for_youtube_but_refused_as_a_facebook_reel():
    yt = compliance.check_video({}, 120.0, "youtube")
    fb = compliance.check_video({}, 120.0, "facebook")
    assert not any(i["level"] == "block" for i in yt)
    assert any(i["id"] == "reel-length" and i["level"] == "block" and "90" in i["detail"] for i in fb)


def test_each_platform_links_its_own_rules():
    yt = compliance.check_metadata("YOU WON'T BELIEVE THIS AMAZING TRICK", "", "youtube")
    fb = compliance.check_metadata("YOU WON'T BELIEVE THIS AMAZING TRICK", "", "facebook")
    assert all("youtube" in i["source"] for i in yt if i["source"])
    assert all(("facebook" in i["source"] or "meta.com" in i["source"] or "fb.com" in i["source"]) for i in fb if i["source"])
    assert compliance.summarise(fb, "facebook")["disclaimer"].count("Facebook") == 1


def test_a_long_title_only_blocks_youtube():
    title = "x" * 120
    assert any(i["level"] == "block" for i in compliance.check_metadata(title, "", "youtube"))
    assert not any(i["level"] == "block" for i in compliance.check_metadata(title, "", "facebook"))


def test_the_script_review_is_reworded_for_facebook():
    review = [compliance.item("ai-review", "ok", "No policy issues found in the script",
                              "The automatic read found nothing against the Community Guidelines.", "", compliance.SRC_GUIDE)]
    fb = compliance.review_for("facebook", review)
    assert fb[0]["source"] == compliance.SRC_FB_GUIDE and "Community Standards" in fb[0]["detail"]
    assert compliance.review_for("youtube", review) == review
