package ma.olivesmart.waterbalanceservice;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.client.TestRestTemplate;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.*;
import java.util.*;
import static org.junit.jupiter.api.Assertions.*;
@SpringBootTest(webEnvironment=SpringBootTest.WebEnvironment.RANDOM_PORT,properties={"spring.datasource.url=jdbc:h2:mem:balancetest","app.api-key=test-key"})
class BalanceTest {
 @Autowired TestRestTemplate http;
 @Test void physicalUnitsAndInvalidKc(){var h=new HttpHeaders();h.set("X-API-Key","test-key");
  var body=new HashMap<String,Object>(Map.of("parcelId","test-plot","et0Mm",5,"kc",0.65,"rootDeficitMm",10,"effectiveRainMm",2,"irrigationNetMm",1));
  var r=http.postForEntity("/api/balances",new HttpEntity<>(body,h),Map.class);
  assertEquals(200,r.getStatusCode().value());var data=(Map<?,?>)r.getBody().get("data");
  assertEquals(3.25,((Number)data.get("etcMm")).doubleValue(),1e-8);assertEquals(10.25,((Number)data.get("nextDeficitMm")).doubleValue(),1e-8);
  body.put("kc",-1);assertEquals(400,http.postForEntity("/api/balances",new HttpEntity<>(body,h),String.class).getStatusCode().value());
 }
}