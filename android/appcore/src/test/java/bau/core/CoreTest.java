package bau.core;

import static org.junit.jupiter.api.Assertions.*;

import java.time.LocalDate;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.junit.jupiter.api.Test;

class CoreTest {
    static final String SNAP = "{\"today\":\"2026-12-23\",\"status\":{\"topics_done\":1,\"topics_total\":12,"
        + "\"next\":{\"id\":\"http-apis\",\"title\":\"HTTP APIs\",\"goal\":\"Call one\"}},"
        + "\"opportunities\":["
        + "{\"id\":\"a\",\"org\":\"Org A\",\"title\":\"Later\",\"status\":\"PREPARING\",\"deadline\":\"2027-03-29\",\"category\":\"free-training\"},"
        + "{\"id\":\"b\",\"org\":\"Org B\",\"title\":\"Soon\",\"status\":\"QUALIFICATION REVIEW\",\"deadline\":\"2027-01-03\",\"next_action\":\"Map evidence\",\"category\":\"job\"},"
        + "{\"id\":\"c\",\"org\":\"Org C\",\"title\":\"Gone\",\"status\":\"CLOSED\",\"deadline\":\"2026-12-30\"},"
        + "{\"id\":\"d\",\"org\":\"Org D\",\"title\":\"No date\",\"status\":\"MONITOR FOR NEXT COHORT\",\"deadline\":\"\"}],"
        + "\"statuses\":[\"NEW\",\"PREPARING\"],"
        + "\"topics\":[{\"id\":\"t\",\"title\":\"T\",\"goal\":\"g\",\"practice\":\"p\",\"done\":true,\"lesson\":\"L \\\"q\\\" \\u00e9\"}]}";

    @Test void jsonRoundTripsAndRejectsJunk() {
        Map<String, Object> m = Json.object("{\"a\":[1,2.5,\"x\\ny\",true,null],\"b\":{}}");
        assertEquals("{\"a\":[1,2.5,\"x\\ny\",true,null],\"b\":{}}", Json.write(m));
        assertThrows(IllegalArgumentException.class, () -> Json.parse("{\"a\":1"));
        assertThrows(IllegalArgumentException.class, () -> Json.parse("[1] x"));
    }

    @Test void snapshotReadsAndSortsTheBoard() {
        Career.Snapshot s = Career.Snapshot.parse(SNAP);
        LocalDate today = LocalDate.of(2026, 12, 23);
        assertEquals(12, s.topicsTotal);
        assertEquals("HTTP APIs", s.nextTitle);
        assertEquals("L \"q\" \u00e9", s.topics.get(0).lesson);
        List<String> order = new ArrayList<>();
        for (Career.Opportunity o : s.board(today)) order.add(o.id());
        assertEquals(Arrays.asList("b", "a", "d", "c"), order);
        assertEquals("b", s.mostUrgent(today).id());
        assertEquals(11, s.mostUrgent(today).daysLeft(today));
        assertEquals("Free training (not a job)", s.opportunities.get(0).kindLabel());
    }

    @Test void remindersSkipClosedAndPastAndKeepOrder() {
        Career.Snapshot s = Career.Snapshot.parse(SNAP);
        List<Career.Reminder> r = Career.plan(s, new ArrayList<>(), LocalDateTime.of(2026, 12, 23, 12, 0));
        assertEquals("career.opp.b.7", r.get(0).id);
        assertEquals(LocalDateTime.of(2026, 12, 27, 9, 0), r.get(0).when);
        assertTrue(r.stream().noneMatch(x -> x.id.contains(".c.")));
        assertTrue(r.stream().anyMatch(x -> x.id.equals("career.opp.b.0") && x.when.getHour() == 8));
        assertEquals("Due TODAY: Org B", r.stream().filter(x -> x.id.equals("career.opp.b.0")).findFirst().get().title);
        for (int i = 1; i < r.size(); i++) assertFalse(r.get(i).when.isBefore(r.get(i - 1).when));
    }

    @Test void notebookReviewsAndSurvivesARoundTrip() {
        Career.Page p = new Career.Page();
        p.title = "Fallbacks";
        p.created = LocalDate.of(2026, 12, 20);
        p.parts.put("purpose", "why, \"quoted\"");
        assertEquals(LocalDate.of(2026, 12, 21), p.reviewDays().get(0));
        assertTrue(p.reviewDue(LocalDate.of(2026, 12, 21)));
        p.reviewed = 3;
        assertFalse(p.reviewDue(LocalDate.of(2027, 1, 30)));
        Career.Page back = Career.readPages(Career.writePages(List.of(p))).get(0);
        assertEquals("why, \"quoted\"", back.parts.get("purpose"));
        assertEquals(3, back.reviewed);
        assertTrue(Career.readPages("not json").isEmpty());
    }

    @Test void endpointIsHttpsOnlyWithARealKeyInAHeader() {
        String key = "abcdefghijklmnop1234";
        assertNull(Career.endpoint("http://x.example/", key, "/api/learn"));
        assertNull(Career.endpoint("https://x.example/", "short", "/api/learn"));
        assertNull(Career.endpoint("https://x.example/", "has space in it ok?", "/api/learn"));
        assertArrayEquals(new String[] {"https://x.example/api/learn", key},
            Career.endpoint(" https://x.example/?k=" + key + "#z ", "", "/api/learn"));
        assertEquals("https://x.example:8443/api/learn/opp", Career.endpoint("https://x.example:8443", key, "/api/learn/opp")[0]);
        assertEquals("{\"id\":\"b\",\"status\":\"PREPARING\"}", Career.statusBody("b", "PREPARING"));
    }

    @Test void theTenDemosAreWhole() {
        assertEquals(10, Studio.DEMOS.size());
        Set<String> keys = new HashSet<>();
        for (Studio.Demo d : Studio.DEMOS) {
            assertTrue(keys.add(d.key), d.key);
            assertNotNull(d.field(d.titleField), d.key);
            if (d.dateField != null) assertEquals(Studio.Kind.DATE, d.field(d.dateField).kind, d.key);
            if (d.amountField != null) assertNotNull(d.field(d.amountField), d.key);
            if (d.groupField != null) assertEquals(Studio.Kind.CHOICE, d.field(d.groupField).kind, d.key);
        }
        assertTrue(Studio.demo("assistant").isAssistant);
        assertTrue(Studio.demo("contractor").usesPhotos());
    }

    @Test void recordsSummariseExportRemindAndCheck() {
        Studio.Demo d = Studio.demo("booking");
        Studio.Record a = new Studio.Record();
        a.put("client", "Ann, \"A\"");
        a.put("service", "Standard");
        a.put("when", "2027-01-05T10:00");
        a.put("price", "40");
        Studio.Record b = new Studio.Record();
        b.put("client", "Bo");
        b.put("service", "Standard");
        b.put("when", "2026-12-01T10:00");
        b.put("price", "25.5");
        List<Studio.Record> rs = Studio.readRecords(Studio.writeRecords(List.of(a, b)));
        LocalDateTime now = LocalDateTime.of(2026, 12, 23, 12, 0);
        Studio.Summary s = Studio.summary(d, rs, now);
        assertEquals(2, s.count);
        assertEquals(65.5, s.total, 1e-9);
        assertEquals("Standard", s.groups.get(0).getKey());
        assertEquals(1, s.upcoming.size());
        String csv = Studio.csv(d, rs);
        assertTrue(csv.startsWith("Client,Service,When,Price,Confirmed,Client phone\n"));
        assertTrue(csv.contains("\"Ann, \"\"A\"\"\""));
        List<Studio.Reminder> r = Studio.reminders(d, rs, now);
        assertEquals(1, r.size());
        assertEquals(LocalDateTime.of(2027, 1, 5, 9, 30), r.get(0).at);
        Studio.Record bad = new Studio.Record();
        bad.put("price", "lots");
        bad.put("service", "Huge");
        bad.put("when", "tomorrow");
        assertEquals(List.of("Client is empty", "Service must be one of the choices", "When is not a date",
            "Price must be a number"), Studio.problems(d, bad));
    }

    @Test void assistantBodyAndReply() {
        List<String[]> h = new ArrayList<>();
        for (int i = 0; i < 30; i++) h.add(new String[] {"user", "m" + i});
        Map<String, Object> body = Json.object(Studio.chatBody(h, "openai/gpt-oss-120b"));
        assertEquals(21, Json.list(body, "messages").size());
        assertEquals("openai/gpt-oss-120b", Json.str(body, "model"));
        assertEquals("Hi", Studio.chatReply("{\"choices\":[{\"message\":{\"content\":\" Hi \"}}]}"));
        assertNull(Studio.chatReply("{\"error\":\"x\"}"));
        assertNull(Studio.chatReply("<html>"));
    }
}
