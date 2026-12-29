package ma.olivesmart.common;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.*;
public interface Events extends JpaRepository<StoredEvent,String> {
 Optional<StoredEvent> findTopByKindAndAggregateIdOrderByCreatedAtDesc(String kind,String aggregateId);
 List<StoredEvent> findByKindAndAggregateIdOrderByCreatedAtDesc(String kind,String aggregateId);
}
