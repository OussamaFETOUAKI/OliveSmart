package ma.olivesmart.weatherdataservice;
import ma.olivesmart.common.Store;
import com.fasterxml.jackson.databind.JsonNode;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.client.RestClient;
import org.springframework.beans.factory.annotation.Value;
import java.util.*;
@RestController
public class WeatherController {
 final Store store; final RestClient http; final String worker;
 public WeatherController(Store s,RestClient h,@Value("${worker.url}")String w){store=s;http=h;worker=w;}
 public record Collect(@NotBlank String parcelId,@DecimalMin("-90") @DecimalMax("90") double latitude,@DecimalMin("-180") @DecimalMax("180") double longitude,@Min(-400) @Max(9000) double elevationM){}
 @PostMapping("/api/weather/collect") Object collect(@Valid @RequestBody Collect req){
  JsonNode data=http.post().uri(worker+"/collect/weather").body(req).retrieve().body(JsonNode.class);
  return store.save("weather",req.parcelId(),data);
 }
 @GetMapping("/api/weather/parcels/{id}") Object latest(@PathVariable String id){return store.latest("weather",id);}
}
