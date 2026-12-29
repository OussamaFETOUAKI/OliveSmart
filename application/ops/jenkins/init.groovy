import hudson.security.FullControlOnceLoggedInAuthorizationStrategy
import hudson.security.HudsonPrivateSecurityRealm
import jenkins.model.Jenkins
import org.jenkinsci.plugins.workflow.cps.CpsFlowDefinition
import org.jenkinsci.plugins.workflow.job.WorkflowJob

def jenkins = Jenkins.get()
def password = System.getenv('OLIVE_JENKINS_PASSWORD')
if (!password) {
    throw new IllegalStateException('OLIVE_JENKINS_PASSWORD is required')
}

if (!(jenkins.securityRealm instanceof HudsonPrivateSecurityRealm)) {
    def realm = new HudsonPrivateSecurityRealm(false)
    realm.createAccount('olive-admin', password)
    jenkins.setSecurityRealm(realm)
}
def authorization = new FullControlOnceLoggedInAuthorizationStrategy()
authorization.setAllowAnonymousRead(true)
jenkins.setAuthorizationStrategy(authorization)
jenkins.setNumExecutors(1)

def job = jenkins.getItem('OliveSmart') ?: jenkins.createProject(WorkflowJob, 'OliveSmart')
job.setDescription('Compile et teste les services Spring Boot, puis analyse le code avec SonarQube.')
job.setDefinition(new CpsFlowDefinition(new File('/opt/olive/Jenkinsfile').getText('UTF-8'), true))
job.save()
jenkins.save()
