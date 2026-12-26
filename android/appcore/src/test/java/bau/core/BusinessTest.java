package bau.core;

import static org.junit.jupiter.api.Assertions.*;

import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

class BusinessTest {
    static final String DESK = "{\"kind\":\"bau-desk\",\"exported_at\":\"2026-12-26T16:00:00Z\",\"desk\":{"
        + "\"sales\":{\"next\":\"review 30 leads\",\"state\":{\"top_leads\":[{\"name\":\"Bobson Construction\","
        + "\"url\":\"https://bobson.example/\",\"trade\":\"remodeling contractor\",\"city\":\"Detroit, MI\",\"score\":87,"
        + "\"offer\":\"receptionist\",\"offer_price\":\"129.00\",\"gaps\":[\"there is no FAQ\",\"no online booking\"]}]}},"
        + "\"services\":{\"next\":\"take an order\",\"state\":{\"offers\":{\"receptionist\":{\"name\":\"Receptionist Knowledge Pack\",\"price\":\"129.00\"}}}},"
        + "\"affiliate\":{\"next\":\"post the drafts\",\"state\":{\"offers\":[{\"merchant\":\"Inc Authority\",\"product\":\"LLC formation\","
        + "\"link\":\"https://go.example/a\",\"disclosure\":\"#ad - I earn a commission\",\"channels\":[\"tiktok\"],\"keywords\":[\"llc\"]}]}},"
        + "\"clips\":{\"next\":\"footage folder empty\",\"state\":{\"campaigns\":[{\"name\":\"Xmas\",\"seconds\":45,\"platforms\":[\"tiktok\"],"
        + "\"caption\":\"Watch the full movie: https://m.example\",\"hashtags\":[\"christmasmovie\",\"#film\"]}]}},"
        + "\"products\":{\"next\":\"share links\",\"state\":{\"on_gumroad\":[{\"name\":\"Checklist\",\"published\":true,"
        + "\"formatted_price\":\"$7\",\"short_url\":\"https://g.example/l/a\"},{\"name\":\"Draft\",\"published\":false}]}},"
        + "\"platforms\":{\"next\":\"every site is connected\",\"state\":{}},\"floor\":{\"next\":\"low health: Sable\",\"state\":{}}}}";

    static Business.Desk desk() { return Business.Desk.parse(DESK); }

    @Test void readsTheDeskAndRefusesOtherFiles() {
        Business.Desk d = desk();
        assertEquals(7, d.departments.size());
        assertEquals("Bobson Construction", Json.str(d.leads().get(0), "name"));
        assertEquals(1, d.products().size(), "only published products");
        assertEquals("Receptionist Knowledge Pack", d.offerName("receptionist"));
        assertThrows(IllegalArgumentException.class, () -> Business.Desk.parse("{\"opportunities\":[]}"));
        assertThrows(IllegalArgumentException.class, () -> Business.Desk.parse("not json"));
    }

    @Test void briefingIsEveryDepartmentsNextStepWithoutAModel() {
        String b = Business.briefing(desk());
        assertTrue(b.startsWith("Sales: review 30 leads"), b);
        assertTrue(b.contains("Floor: low health: Sable"));
    }

    @Test void thePitchCarriesOnlyTheLeadsOwnFacts() {
        String u = Business.pitch(desk(), desk().leads().get(0)).get(1)[1];
        assertTrue(u.contains("Bobson Construction") && u.contains("there is no FAQ"));
        assertTrue(u.contains("Receptionist Knowledge Pack, $129.00"));
        assertTrue(u.contains("No promises of results"));
    }

    @Test void theDisclosureAndLinkArePutThereByCode() {
        Map<String, Object> o = desk().offers().get(0);
        String s = Business.withDisclosure("Hook: forming an LLC?", o);
        assertTrue(s.startsWith("CAPTION FIRST LINE (required): #ad - I earn a commission"), s);
        assertTrue(s.endsWith("Link: https://go.example/a"));
    }

    @Test void aClipCaptionKeepsTheCampaignsCaptionHashtagsAndLabel() {
        Map<String, Object> c = desk().campaigns().get(0);
        assertEquals(List.of("Best scene ever", "Wait for it"), Business.lines("1. Best scene ever\nnot this\n2) Wait for it"));
        String cap = Business.caption("1. Best scene ever", c);
        assertEquals("Best scene ever\nWatch the full movie: https://m.example\n#christmasmovie #film #ad", cap);
    }

    @Test void warningsCatchPromisesAndYouthWords() {
        assertEquals(List.of("guaranteed", "kids"), Business.warnings("Guaranteed leads, great for kids"));
        assertTrue(Business.warnings("A plain helpful message").isEmpty());
    }

    @Test void productPostGetsItsLinkFromCode() {
        Map<String, Object> p = desk().products().get(0);
        assertTrue(Business.post(p).get(1)[1].contains("Checklist, $7"));
        assertTrue(Business.withLink("Post", p).endsWith("Link: https://g.example/l/a"));
    }
}
