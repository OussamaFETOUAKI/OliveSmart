package ma.olivesmart.soilsensorservice;
import ma.olivesmart.common.Store;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import org.springframework.web.bind.annotation.*;
import java.time.Instant;
@RestController
public class SoilController {
 final Store store; public SoilController(Store s){store=s;}
 public record Profile(@NotBlank String parcelId,@DecimalMin("0.01") @DecimalMax("10000") double areaHa,@DecimalMin("0.1") @DecimalMax("1") double efficiency,@DecimalMin("0.1") @DecimalMax("1.5") double kc,@DecimalMin("1") @DecimalMax("100") double maxDoseMm,boolean agronomistApproved){}
 public record Sensor(@NotBlank String parcelId,@NotNull Instant measuredAt,@DecimalMin("0") @DecimalMax("100") double soilMoisturePercent,@DecimalMin("0") @DecimalMax("500") double rootDeficitMm,@NotBlank String calibrationId){}
 @PostMapping("/api/plots") Object profile(@Valid @RequestBody Profile p){return store.save("profile",p.parcelId(),p);}
 @GetMapping("/api/plots/{id}") Object profile(@PathVariable String id){return store.latest("profile",id);}
 @PostMapping("/api/sensors/readings") Object sensor(@Valid @RequestBody Sensor r){if(r.measuredAt().isAfter(Instant.now().plusSeconds(300)))throw new IllegalArgumentException("Future sensor measurement");return store.save("sensor",r.parcelId(),r);}
 @GetMapping("/api/sensors/readings/{id}") Object sensor(@PathVariable String id){return store.latest("sensor",id);}
}
