import Foundation
import XCTest
@testable import JarvisCore

final class BusinessTests: XCTestCase {
    let key = "abcdefghijklmnop1234"
    // the shape GET /api/desk sends (src/bau/desk.py), with odd fields that must not break it
    var sample: String { Self.deskJSON }
    static let deskJSON = #"""
    {"sales":{"about":"x","next":"review 30 leads","state":{"hunt_on":false,"top_leads":[
       {"id":"hc_1","name":"Bobson Construction","url":"https://bobson.example/","trade":"remodeling contractor",
        "city":"Detroit, MI","score":87,"offer":"receptionist","offer_price":"129.00","gaps":["there is no FAQ",null]}]}},
     "services":{"next":"take an order","state":{"offers":{"receptionist":{"name":"Receptionist Knowledge Pack","price":"129.00"}}}},
     "affiliate":{"next":"post the drafts","state":{"offers":[{"id":"inc","merchant":"Inc Authority","product":"LLC formation",
        "commission":"$125","link":"https://go.example/a","disclosure":"#ad - I earn a commission","channels":["tiktok"],
        "keywords":["llc"],"score":9.5,"verdict":null}]}},
     "clips":{"next":"footage folder empty","state":{"campaigns":[{"id":"x","name":"Xmas","network":"contentrewards",
        "seconds":45,"platforms":["tiktok"],"caption":"Watch the full movie: https://m.example",
        "hashtags":["christmasmovie","#film"],"rate_per_1k":1.5,"payout":[1.5,400]}]}},
     "products":{"next":"share links","state":{"on_gumroad":[{"name":"Checklist","published":true,"formatted_price":"$7",
        "short_url":"https://g.example/l/a","sales_count":0,"sales_usd_cents":0.0},{"name":"Draft","published":false}]}},
     "platforms":{"next":"every site is connected","state":{}},"floor":{"next":"low health: Sable","state":{"workers":[]}}}
    """#

    func desk() throws -> Desk { try JSONDecoder().decode(Desk.self, from: Data(sample.utf8)) }

    func testTheDeskIsReadWithItsLeadsOffersCampaignsAndPublishedProducts() throws {
        let d = try desk()
        XCTAssertEqual(d.leads.first?.name, "Bobson Construction")
        XCTAssertEqual(d.leads.first?.gaps, ["there is no FAQ"])
        XCTAssertEqual(d.offers.first?.disclosure, "#ad - I earn a commission")
        XCTAssertEqual(d.campaigns.first?.hashtags, ["christmasmovie", "#film"])
        XCTAssertEqual(d.products.map(\.name), ["Checklist"])
        XCTAssertEqual(d.offerName("receptionist"), "Receptionist Knowledge Pack")
    }

    func testBriefingIsEveryDepartmentsNextStepInOrder() throws {
        let b = Business.briefing(try desk())
        XCTAssertTrue(b.hasPrefix("Sales: review 30 leads\nServices: take an order"), b)
        XCTAssertTrue(b.hasSuffix("Floor: low health: Sable"))
    }

    func testTheTextsCarryWhatMustBeThereByCode() throws {
        let d = try desk()
        let p = Business.pitch(d, d.leads[0])
        XCTAssertTrue(p.contains("Receptionist Knowledge Pack, $129.00") && p.contains("there is no FAQ"))
        let s = Business.withDisclosure("Hook: forming an LLC?", d.offers[0])
        XCTAssertTrue(s.hasPrefix("CAPTION FIRST LINE (required): #ad - I earn a commission"))
        XCTAssertTrue(s.hasSuffix("Link: https://go.example/a"))
        XCTAssertEqual(Business.lines("1. Best scene ever\nnot this\n2) Wait for it"), ["Best scene ever", "Wait for it"])
        XCTAssertEqual(Business.caption("1. Best scene ever", d.campaigns[0]),
                       "Best scene ever\nWatch the full movie: https://m.example\n#christmasmovie #film #ad")
        XCTAssertTrue(Business.withLink("Post", d.products[0]).hasSuffix("Link: https://g.example/l/a"))
    }

    func testWarningsCatchPromisesAndYouthWords() {
        XCTAssertEqual(Business.warnings("Guaranteed leads, great for kids"), ["guaranteed", "kids"])
        XCTAssertTrue(Business.warnings("A plain helpful message").isEmpty)
    }

    func testTheDeskComesFromTheLaptopWithTheKeyInAHeader() async throws {
        let http = FakeHTTP([(200, sample)])
        let d = try await DeskClient(http: http).fetch(address: "https://bau.ts.net", key: key)
        XCTAssertEqual(d.leads.count, 1)
        XCTAssertEqual(http.sent[0].url?.absoluteString, "https://bau.ts.net/api/desk")
        XCTAssertEqual(http.sent[0].value(forHTTPHeaderField: "X-Jarvis-Key"), key)
        do {
            _ = try await DeskClient(http: FakeHTTP([(403, "{}")])).fetch(address: "https://bau.ts.net", key: key)
            XCTFail("a refused key must be said")
        } catch { XCTAssertEqual(error as? WorkstationError, .wrongKey) }
    }
}
