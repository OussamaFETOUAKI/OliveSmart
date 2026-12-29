package ma.olivesmart.waterbalanceservice;
import ma.olivesmart.common.Store;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import org.springframework.web.bind.annotation.*;
import java.util.Map;
@RestController
public class BalanceController {
 final Store store;public BalanceController(Store s){store=s;}
 public record Balance(@NotBlank String parcelId,@DecimalMin("0") @DecimalMax("100") double et0Mm,@DecimalMin("0.1") @DecimalMax("1.5") double kc,@DecimalMin("0") @DecimalMax("500") double rootDeficitMm,@DecimalMin("0") @DecimalMax("500") double effectiveRainMm,@DecimalMin("0") @DecimalMax("500") double irrigationNetMm){}
 @PostMapping("/api/balances") Object calculate(@Valid @RequestBody Balance r){double etc=r.kc()*r.et0Mm();double deficit=Math.max(0,r.rootDeficitMm()+etc-r.effectiveRainMm()-r.irrigationNetMm());return store.save("balance",r.parcelId(),Map.of("input",r,"etcMm",etc,"nextDeficitMm",deficit,"mode","SIMULATION","warning","One-day simplified balance; no drainage/capillary flow/root growth model"));}
 @GetMapping("/api/balances/{id}") Object latest(@PathVariable String id){return store.latest("balance",id);}
}
