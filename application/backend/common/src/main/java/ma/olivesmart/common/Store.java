package ma.olivesmart.common;
import com.fasterxml.jackson.databind.*;
import org.springframework.stereotype.Service;
import org.springframework.http.HttpStatus;
import org.springframework.web.server.ResponseStatusException;
import java.util.*;
@Service
public class Store {
 private final Events events; private final ObjectMapper json;
 public Store(Events events,ObjectMapper json){this.events=events;this.json=json;}
 public JsonNode tree(String body){try{return json.readTree(body);}catch(Exception e){throw new IllegalArgumentException("Invalid JSON");}}
 public JsonNode save(String kind,String aggregate,Object value){return saveId(UUID.randomUUID().toString(),kind,aggregate,value);}
 public JsonNode saveId(String id,String kind,String aggregate,Object value){
  try{String body=json.writeValueAsString(value);var old=events.findById(id);
   if(old.isPresent()){if(!tree(old.get().body).equals(tree(body)))throw new ResponseStatusException(HttpStatus.CONFLICT,"Idempotency key reused with another payload");return envelope(old.get());}
   return envelope(events.saveAndFlush(new StoredEvent(id,kind,aggregate,body)));
  }catch(ResponseStatusException e){throw e;}catch(Exception e){throw new IllegalStateException("Cannot persist event",e);}
 }
 public JsonNode latest(String kind,String aggregate){return events.findTopByKindAndAggregateIdOrderByCreatedAtDesc(kind,aggregate).map(e->tree(e.body)).orElseThrow(()->new ResponseStatusException(HttpStatus.NOT_FOUND,"No matching observation"));}
 public List<JsonNode> history(String kind,String aggregate){return events.findByKindAndAggregateIdOrderByCreatedAtDesc(kind,aggregate).stream().map(this::envelope).toList();}
 private JsonNode envelope(StoredEvent e){var out=json.createObjectNode();out.put("id",e.id);out.put("createdAt",e.createdAt.toString());out.set("data",tree(e.body));return out;}
}
