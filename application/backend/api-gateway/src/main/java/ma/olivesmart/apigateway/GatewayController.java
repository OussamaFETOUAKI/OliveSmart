package ma.olivesmart.apigateway;
import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.web.bind.annotation.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.web.client.RestClient;
import org.springframework.http.*;
import java.net.URI;
@RestController
public class GatewayController {
 final RestClient http;final String weather,soil,balance,recommendation,tracking,worker;
 public GatewayController(RestClient h,@Value("${weather.url}")String w,@Value("${soil.url}")String s,@Value("${balance.url}")String b,@Value("${recommendation.url}")String r,@Value("${tracking.url}")String t,@Value("${worker.url}")String ai){http=h;weather=w;soil=s;balance=b;recommendation=r;tracking=t;worker=ai;}
 @RequestMapping(value="/api/**",method={RequestMethod.GET,RequestMethod.POST}) ResponseEntity<byte[]> forward(HttpServletRequest req,@RequestBody(required=false) JsonNode body){
  String path=req.getRequestURI(),base;
  if(path.startsWith("/api/weather/"))base=weather;
  else if(path.startsWith("/api/plots")||path.startsWith("/api/sensors/"))base=soil;
  else if(path.startsWith("/api/balances"))base=balance;
  else if(path.startsWith("/api/irrigation/recommendations"))base=recommendation;
  else if(path.startsWith("/api/irrigation/events"))base=tracking;
  else if(path.startsWith("/api/ai/")){base=worker;path=path.substring("/api/ai".length());}
  else return ResponseEntity.notFound().build();
  var spec=http.method(HttpMethod.valueOf(req.getMethod())).uri(URI.create(base+path));
  if(req.getHeader("Idempotency-Key")!=null)spec.header("Idempotency-Key",req.getHeader("Idempotency-Key"));
  if(body!=null)spec.contentType(MediaType.APPLICATION_JSON).body(body);
  return spec.exchange((request,response)->ResponseEntity.status(response.getStatusCode()).contentType(MediaType.APPLICATION_JSON).body(response.getBody().readAllBytes()));
 }
}
