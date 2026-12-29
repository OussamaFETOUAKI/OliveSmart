package ma.olivesmart.irrigationtrackingservice;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.client.TestRestTemplate;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.*;
import java.util.*;
import static org.junit.jupiter.api.Assertions.*;
@SpringBootTest(webEnvironment=SpringBootTest.WebEnvironment.RANDOM_PORT,properties={"spring.datasource.url=jdbc:h2:mem:trackingtest","app.api-key=test-key"})
class TrackingTest {
 @Autowired TestRestTemplate http;
 HttpEntity<Map<String,Object>> request(double volume){var headers=new HttpHeaders();headers.set("X-API-Key","test-key");headers.set("Idempotency-Key","test-retry-1");return new HttpEntity<>(Map.of("parcelId","test-plot","appliedAt","2026-01-01T12:00:00Z","volumeM3",volume,"source","test fixture"),headers);}
 @Test void authenticationAndIdempotency(){
  assertEquals(401,http.getForEntity("/api/irrigation/events/test-plot",String.class).getStatusCode().value());
  var a=http.postForEntity("/api/irrigation/events",request(3),Map.class);
  var b=http.postForEntity("/api/irrigation/events",request(3),Map.class);
  assertEquals(200,a.getStatusCode().value());assertEquals(a.getBody().get("id"),b.getBody().get("id"));
  assertEquals(409,http.postForEntity("/api/irrigation/events",request(4),String.class).getStatusCode().value());
 }
}