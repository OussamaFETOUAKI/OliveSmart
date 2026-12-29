package ma.olivesmart.irrigationrecommendationservice;
import ma.olivesmart.common.Store;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.client.*;
import org.springframework.beans.factory.annotation.Value;
import java.time.*;
import java.util.*;
@RestController
public class RecommendationController {
 final Store store;final RestClient http;final ObjectMapper json;final String weather,soil,worker;
 public RecommendationController(Store s,RestClient h,ObjectMapper j,@Value("${weather.url}")String w,@Value("${soil.url}")String so,@Value("${worker.url}")String ai){store=s;http=h;json=j;weather=w;soil=so;worker=ai;}
 public record Request(@NotBlank @Pattern(regexp="[a-zA-Z0-9_-]{1,80}") String parcelId,@Min(3) @Max(14) int horizonDays){}
 @PostMapping("/api/irrigation/recommendations") Object recommend(@Valid @RequestBody Request req){
  if(!List.of(3,7,14).contains(req.horizonDays()))throw new IllegalArgumentException("Supported horizons: 3,7,14");
  var result=json.createObjectNode();result.put("parcelId",req.parcelId());result.put("status","BLOCKED");result.putNull("operationalDoseMm");result.put("fieldValidated",false);
  try{
   var p=http.get().uri(soil+"/api/plots/{id}",req.parcelId()).retrieve().body(JsonNode.class);
   var sensor=http.get().uri(soil+"/api/sensors/readings/{id}",req.parcelId()).retrieve().body(JsonNode.class);
   long age=Duration.between(Instant.parse(sensor.path("measuredAt").asText()),Instant.now()).getSeconds();
   if(age< -300||age>86400){result.put("reason","Sensor stale or future-dated");return store.save("advice",req.parcelId(),result);}
   if(!p.path("agronomistApproved").asBoolean()){result.put("reason","Agronomic profile not approved");return store.save("advice",req.parcelId(),result);}
   var w=http.get().uri(weather+"/api/weather/parcels/{id}",req.parcelId()).retrieve().body(JsonNode.class);
   var payload=json.createObjectNode();payload.put("horizonDays",req.horizonDays());payload.set("dates",w.path("dates"));payload.set("rows",w.path("rows"));payload.set("physicalForecastMm",w.path("physicalForecastMm"));payload.put("asOf",Instant.now().toString());
   var prediction=http.post().uri(worker+"/predict").body(payload).retrieve().body(JsonNode.class);
   result.put("status","RESEARCH_ONLY");result.set("prediction",prediction);result.set("profileSnapshot",p);result.set("sensorSnapshot",sensor);result.put("reason","ETc proxy model; field dose approval is unavailable");
  }catch(RestClientException|DateTimeException e){result.put("reason","Missing, stale, incoherent input or unavailable upstream service");}
  return store.save("advice",req.parcelId(),result);
 }
 @GetMapping("/api/irrigation/recommendations/{id}") Object history(@PathVariable String id){return store.history("advice",id);}
}
