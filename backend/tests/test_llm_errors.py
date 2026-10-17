from app.services.llm_errors import as_http_error, groq_wait_minutes

RATE = 'Groq API error: {"error":{"message":"Rate limit reached for model `openai/gpt-oss-120b` ... Please try again in 12m18.72s. Need more tokens?","type":"tokens","code":"rate_limit_exceeded"}}'


def test_wait_time_is_parsed_in_minutes_rounded_up():
    assert groq_wait_minutes(RATE) == 13
    assert groq_wait_minutes("rate_limit_exceeded ... try again in 2h5m3.2s") == 126
    assert groq_wait_minutes("rate_limit_exceeded ... try again in 41.5s") == 1
    assert groq_wait_minutes("Rate limit reached, no time given") == 5
    assert groq_wait_minutes("some other failure") is None


def test_rate_limit_becomes_a_friendly_429_and_other_errors_stay_500():
    e = as_http_error(Exception(RATE), "Script generation")
    assert e.status_code == 429 and "used up" in e.detail and "13 minutes" in e.detail and e.headers["Retry-After"] == str(13 * 60)
    e = as_http_error(Exception("network down"), "Script generation")
    assert e.status_code == 500 and "Script generation failed: network down" == e.detail
