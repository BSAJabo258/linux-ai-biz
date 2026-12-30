"""The apps' own microphone (the owner, 2026-12-20: "the application microphone doesn't seem to
work" on the tablet and the iPhone, while the devices' own keyboard mics did).

The tablet: Android's WebView refuses the page's getUserMedia unless the app holds
RECORD_AUDIO and grants the request. The iPhone: iOS's permission questions ended the hold
before listening began, and on release the words were read before they were final.
These read the app sources: neither app builds in this test run (CI builds them)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANDROID = ROOT / "android" / "app" / "src" / "main"
IOS = ROOT / "ios" / "Jarvis" / "Sources" / "Jarvis"


def test_the_tablet_app_may_record_and_grants_only_its_own_page_the_microphone():
    manifest = (ANDROID / "AndroidManifest.xml").read_text()
    assert '<uses-permission android:name="android.permission.RECORD_AUDIO" />' in manifest
    assert "android.permission.CAMERA" not in manifest
    app = (ANDROID / "java" / "bau" / "watch" / "MainActivity.java").read_text()
    assert "web.setWebChromeClient(new WebChromeClient() {" in app
    assert "public void onPermissionRequest(PermissionRequest r) { askMic(r); }" in app
    ask = app.split("private void askMic(PermissionRequest r) {", 1)[1].split("\n    }\n", 1)[0]
    # the tunnel's own page, the microphone alone, else refused before anything is granted
    first = ask.strip().splitlines()[0]
    assert first == "if (!local(r.getOrigin()) || !onlyMic(r.getResources())) { r.deny(); return; }"
    only = app.split("static boolean onlyMic(String[] resources) {", 1)[1].split("\n    }\n")[0]
    assert "RESOURCE_AUDIO_CAPTURE.equals(r)) return false;" in only
    assert "RESOURCE_VIDEO_CAPTURE" not in app
    # the owner's no in Android's dialog is a no for the page too
    result = app.split("public void onRequestPermissionsResult(", 1)[1].split("\n    }\n")[0]
    assert "PERMISSION_GRANTED) {\n            r.grant(" in result and "r.deny();" in result


def test_the_iphone_app_waits_for_the_final_words_and_asks_before_listening():
    talk = (IOS / "TalkView.swift").read_text()
    ears = talk.split("@MainActor final class Ears", 1)[1].split("/// Jarvis's voice", 1)[0]
    # release hands over the words only once they are final (or after 2 s)
    assert "func stop(then: @escaping (String) -> Void) {" in ears
    assert "if result?.isFinal == true || error != nil { self.deliver() }" in ears
    assert "try? await Task.sleep(for: .seconds(2))" in ears
    assert "ears.stop { words in" in talk and "ears.heard" not in talk.split("private var mic")[1]
    # the first press only asks: both questions before any listening
    start = ears.split("func start() {", 1)[1].split("\n    }\n", 1)[0]
    assert "AVAudioApplication.requestRecordPermission" in start
    assert "SFSpeechRecognizer.requestAuthorization" in start
    assert start.index("if speech == .authorized && mic == .granted { begin(); return }") < \
        start.index("requestAuthorization")
    # a dead input (a call holds the mic) is said, not a crash in installTap
    assert "guard format.sampleRate > 0, format.channelCount > 0 else {" in ears
    laptop = (IOS / "LaptopView.swift").read_text()
    assert 'let own = origin.protocol == "https" && origin.host == laptop.host' in laptop
    assert "decisionHandler(own && type == .microphone ? .grant : .deny)" in laptop


def test_every_tablet_release_is_signed_with_the_one_permanent_key():
    """Each CI build signed with a new throwaway debug key, so the tablet refused every update
    ("signatures do not match") until the app was removed (the owner, 2026-12-20)."""
    wf = (ROOT / ".github" / "workflows" / "android.yml").read_text()
    build = wf.split("- name: build the app", 1)[1].split("- uses: actions/upload-artifact", 1)[0]
    assert "KEYSTORE_B64: ${{ secrets.BAU_WATCH_KEYSTORE_B64 }}" in build
    assert 'export BAU_WATCH_KEYSTORE="$RUNNER_TEMP/bau-watch.p12"' in build
    # a release to main without the key fails rather than shipping one that will not install
    assert 'elif [ "${GITHUB_EVENT_NAME}" = push ] && [ "${GITHUB_REF}" = refs/heads/main ]; then' \
        in build and "exit 1" in build
    assert build.index("gradle -p android :app:assembleDebug") < build.index("apksigner")
    assert 'grep -qi "certificate SHA-256 digest: ${WATCH_CERT_SHA256}"' in build
    assert 'rm -f "$RUNNER_TEMP/bau-watch.p12"' in build
    gradle = (ROOT / "android" / "app" / "build.gradle.kts").read_text()
    assert 'val keystore = System.getenv("BAU_WATCH_KEYSTORE")' in gradle
    assert 'storePassword = System.getenv("BAU_WATCH_KEY_PASSWORD")' in gradle
    # the key itself never lives in the repository
    assert not list(ROOT.glob("**/*.p12")) and not list(ROOT.glob("**/*.jks"))
