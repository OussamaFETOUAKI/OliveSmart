package ma.olivesmart.common;
import org.springframework.context.annotation.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.web.client.RestClient;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.web.servlet.config.annotation.*;
import jakarta.servlet.http.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
@Configuration
public class ApiConfiguration implements WebMvcConfigurer {
 @Value("${app.api-key}") String apiKey;
 @Bean RestClient restClient(){var f=new SimpleClientHttpRequestFactory();f.setConnectTimeout(5000);f.setReadTimeout(90000);return RestClient.builder().requestFactory(f).defaultHeader("X-API-Key",apiKey).build();}
 @Override public void addInterceptors(InterceptorRegistry r){r.addInterceptor(new org.springframework.web.servlet.HandlerInterceptor(){
  public boolean preHandle(HttpServletRequest q,HttpServletResponse s,Object h)throws Exception {
   String supplied=q.getHeader("X-API-Key");
   if(supplied!=null&&MessageDigest.isEqual(apiKey.getBytes(StandardCharsets.UTF_8),supplied.getBytes(StandardCharsets.UTF_8)))return true;
   s.setStatus(401);s.setContentType("application/json");s.getWriter().write("{\"error\":\"API key required\"}");return false;
  }}).addPathPatterns("/api/**");}
}
