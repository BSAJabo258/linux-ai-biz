package bau.core;

import static org.junit.jupiter.api.Assertions.*;

import java.util.List;
import org.junit.jupiter.api.Test;

class TeamTest {
    static final String WITH_FLOOR = BusinessTest.DESK.replace(
        "\"floor\":{\"next\":\"low health: Sable\",\"state\":{}}",
        "\"floor\":{\"next\":\"low health: Sable\",\"state\":{\"workers\":["
        + "{\"name\":\"Tess\",\"role\":\"researcher\",\"look\":\"researcher\",\"health\":90},"
        + "{\"name\":\"Sable\",\"role\":\"marketer\",\"look\":\"architect\",\"health\":25}]}}");

    @Test void theTeamIsJarvisAndTheFourWorkersWithTheirOwnNamesAndLooks() {
        List<Team.Member> t = Team.roster(Business.Desk.parse(WITH_FLOOR));
        assertEquals(List.of("jarvis", "researcher", "producer", "marketer", "finance"),
            t.stream().map(m -> m.role).toList());
        assertEquals("Tess", t.get(1).name);
        assertEquals(90, t.get(1).health);
        assertEquals("architect", t.get(3).look, "the laptop's floor decides her character");
        assertEquals("analyst", t.get(4).look, "without the floor, the world's own default");
        assertEquals("Producer", t.get(2).name);
    }

    @Test void eachOneHasHerOwnWork() {
        List<Team.Member> t = Team.roster(Business.Desk.parse(WITH_FLOOR));
        assertEquals("Plan my business day", t.get(0).jobs.get(0).label);
        assertEquals("First message to Bobson Construction", t.get(1).jobs.get(0).label);
        assertEquals("review 30 leads", t.get(1).next);
        Team.Job video = t.get(2).jobs.get(0), caps = t.get(2).jobs.get(1);
        assertTrue(video.finish.apply("x").startsWith("CAPTION FIRST LINE (required): #ad"));
        assertTrue(caps.hooks && "Xmas".equals(Json.str(caps.campaign, "name")));
        assertTrue(t.get(3).jobs.get(0).finish.apply("x").endsWith("Link: https://g.example/l/a"));
        assertTrue(t.get(4).jobs.get(0).prompt.get(1)[1].contains("Receptionist Knowledge Pack: $129.00"));
    }

    @Test void askingHerKeepsTheRulesAndWhoSheIs() {
        List<String[]> m = Business.askHer(Business.Desk.parse(WITH_FLOOR), "Tess", "sales researcher", "Who first?");
        assertTrue(m.get(0)[1].startsWith(Business.RULES));
        assertTrue(m.get(0)[1].contains("You are Tess, the team's sales researcher."));
        assertEquals("Who first?", m.get(1)[1]);
    }
}
