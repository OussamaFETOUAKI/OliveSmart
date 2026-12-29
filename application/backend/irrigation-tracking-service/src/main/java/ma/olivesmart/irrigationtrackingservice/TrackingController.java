package ma.olivesmart.irrigationtrackingservice;
import ma.olivesmart.common.Store;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import org.springframework.web.bind.annotation.*;
import java.time.Instant;
import java.util.UUID;
import java.nio.charset.StandardCharsets;
@RestController
public class TrackingController {
 final Store store;public TrackingController(Store s){store=s;}
 public record Watering(@NotBlank String parcelId,@NotNull Instant appliedAt,@DecimalMin("0.001") @DecimalMax("1000000") double volumeM3,@NotBlank String source){}
 @PostMapping("/api/irrigation/events") Object save(@RequestHeader("Idempotency-Key") String key,@Valid @RequestBody Watering r){
  if(key.isBlank()||key.length()>100)throw new IllegalArgumentException("Invalid idempotency key");
  if(r.appliedAt().isAfter(Instant.now().plusSeconds(300)))throw new IllegalArgumentException("Future irrigation event");
  String id=UUID.nameUUIDFromBytes(("watering:"+r.parcelId()+":"+key).getBytes(StandardCharsets.UTF_8)).toString();return store.saveId(id,"watering",r.parcelId(),r);
 }
 @GetMapping("/api/irrigation/events/{id}") Object history(@PathVariable String id){return store.history("watering",id);}
}
