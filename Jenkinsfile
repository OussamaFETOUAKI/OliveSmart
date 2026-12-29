node {
    stage('Sources locales') {
        deleteDir()
        sh 'mkdir backend && tar -C /opt/olive/backend --exclude=target -cf - . | tar -C backend -xf -'
    }
    stage('Build et tests') {
        try {
            sh 'mvn -B -ntp -f backend/pom.xml verify'
        } finally {
            junit allowEmptyResults: true, testResults: 'backend/**/target/surefire-reports/TEST-*.xml'
        }
    }
    stage('Analyse SonarQube') {
        sh '''#!/bin/sh
set -eu
test -s /opt/olive/sonar-token
export SONAR_TOKEN="$(cat /opt/olive/sonar-token)"
mvn -B -ntp -f backend/pom.xml org.sonarsource.scanner.maven:sonar-maven-plugin:5.1.0.4751:sonar \
    -Dsonar.host.url=http://sonarqube:9000 -Dsonar.projectKey=olivesmart -Dsonar.projectName=OliveSmart \
    -Dsonar.qualitygate.wait=true
'''
    }
}
