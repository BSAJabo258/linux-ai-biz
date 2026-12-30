package bau.core;

import static org.junit.jupiter.api.Assertions.*;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

class CoachTest {
    static final LocalDate TODAY = LocalDate.of(2026, 12, 23);

    static Career.Snapshot snap() { return Career.Snapshot.parse(CoreTest.SNAP); }

    @Test void briefingListsWhatIsDueWithoutAModel() {
        String b = Coach.briefing(snap(), TODAY);
        assertTrue(b.startsWith("Org B (Soon): 11 days left. Next: Map evidence"), b);
        assertFalse(b.contains("Org C"), "closed items are left out");
        assertFalse(b.contains("Org D"), "items with no date are left out");
        assertNull(Coach.briefing(Career.Snapshot.parse("{\"opportunities\":[]}"), TODAY));
    }

    @Test void contextCarriesTheRulesAndTheDeadlines() {
        String c = Coach.context(snap(), TODAY);
        assertTrue(c.contains("Never invent experience"));
        assertTrue(c.contains("Today is 2026-12-23"));
        assertTrue(c.indexOf("Org B") < c.indexOf("Org A"));
        assertTrue(c.contains("Next learning topic: HTTP APIs"));
    }

    @Test void requirementsSplitAndGapsAreTheUnanswered() {
        Map<String, Object> m = Json.object("{\"id\":\"x\",\"org\":\"O\",\"title\":\"T\","
            + "\"required\":\"Python or TypeScript fundamentals; Built functional apps. Experience with APIs\","
            + "\"documents\":\"Resume\\nCover letter\"}");
        Career.Opportunity o = Career.Opportunity.from(m);
        List<String> r = Coach.requirements(o);
        assertEquals(List.of("Python or TypeScript fundamentals", "Built functional apps", "Experience with APIs",
            "Resume", "Cover letter"), r);
        Map<String, String> ev = new java.util.HashMap<>(Map.of("Resume", "have one", "Built functional apps", " "));
        assertEquals(List.of("Python or TypeScript fundamentals", "Built functional apps", "Experience with APIs",
            "Cover letter"), Coach.gaps(r, ev));
        String prompt = Coach.draft(o, r, ev).get(1)[1];
        assertTrue(prompt.contains("- Resume: have one"));
        assertTrue(prompt.contains("Do not add anything I did not write"));
    }

    @Test void quizQuestionsAndGradesAreReadFromLooseAnswers() {
        String text = "Here you go:\n1. What is an API key?\n2) Why send it in a header?\n**3. What does 401 mean?**\nGood luck!";
        assertEquals(List.of("What is an API key?", "Why send it in a header?", "What does 401 mean?"), Coach.questions(text));
        assertEquals(List.of("Is it ok?"), Coach.questions("- Is it ok?\nnot a question"));
        assertEquals(2, Coach.score("Nice.\nSCORE: 2"));
        assertEquals(1, Coach.score("SCORE: 0 at first... final SCORE: 1"));
        assertEquals(-1, Coach.score("no grade"));
        assertTrue(Coach.passed(List.of(2, 2, 1)));
        assertFalse(Coach.passed(List.of(2, 2, 0)));
        assertFalse(Coach.passed(List.of(2, 2)));
    }

    @Test void lessonKeepsThePracticeUnsolved() {
        Career.Topic t = snap().topics.get(0);
        String p = Coach.lesson(t).get(1)[1];
        assertTrue(p.contains("without solving it: " + t.practice));
    }

    @Test void notesSurviveAndWinOverTheImport() {
        Coach.Notes n = new Coach.Notes();
        n.evidenceFor("b").put("Resume", "updated \"today\"");
        n.drafts.put("b", "draft text");
        n.status.put("b", "PREPARING");
        n.next.put("b", "Send resume to a friend");
        n.best.put("t", 5);
        Coach.Notes back = Coach.Notes.read(n.write());
        assertEquals("updated \"today\"", back.evidenceFor("b").get("Resume"));
        Career.Snapshot s = snap();
        s.topics.get(0).done = false;
        back.apply(s);
        Career.Opportunity b = s.opportunities.stream().filter(o -> o.id().equals("b")).findFirst().get();
        assertEquals("PREPARING", b.get("status"));
        assertEquals("Send resume to a friend", b.get("next_action"));
        assertTrue(s.topics.get(0).done);
        assertTrue(Coach.Notes.read("garbage").drafts.isEmpty());
        List<String[]> plan = Coach.planDay(s, TODAY);
        assertEquals("system", plan.get(0)[0]);
        assertEquals(2, new ArrayList<>(plan).size());
    }
}
