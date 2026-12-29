package ma.olivesmart.common;
import org.springframework.web.bind.annotation.*;
import org.springframework.http.*;
import org.springframework.web.client.RestClientException;
import java.util.Map;
@RestControllerAdvice
public class Errors {
 @ExceptionHandler(IllegalArgumentException.class) ResponseEntity<?> invalid(IllegalArgumentException e){return ResponseEntity.badRequest().body(Map.of("error",e.getMessage()));}
 @ExceptionHandler(RestClientException.class) ResponseEntity<?> upstream(RestClientException e){return ResponseEntity.status(503).body(Map.of("error","Upstream service unavailable or rejected input"));}
}
