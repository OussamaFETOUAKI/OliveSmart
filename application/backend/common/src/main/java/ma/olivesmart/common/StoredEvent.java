package ma.olivesmart.common;
import jakarta.persistence.*;
import java.time.Instant;
@Entity @Table(indexes=@Index(columnList="kind,aggregateId,createdAt"))
public class StoredEvent {
 @Id public String id;
 @Column(nullable=false) public String kind;
 @Column(nullable=false) public String aggregateId;
 @Column(nullable=false) public Instant createdAt;
 @Column(length=1000000,nullable=false) public String body;
 public StoredEvent() {}
 public StoredEvent(String id,String kind,String aggregateId,String body) {this.id=id;this.kind=kind;this.aggregateId=aggregateId;this.body=body;this.createdAt=Instant.now();}
}
