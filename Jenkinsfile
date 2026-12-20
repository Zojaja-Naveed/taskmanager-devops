// CI/CD pipeline for the Task Manager microservices.
// Fetch -> Build -> Unit tests -> Docker images -> Functional tests
//       -> Kubernetes deploy -> Monitoring -> Cleanup
// A failed stage stops the pipeline: the stages after it are skipped.
//
// Jenkins credentials used (Manage Jenkins > Credentials):
//   dockerhub          Username with password (DockerHub user + access token)
//   postgres-password  Secret text (POSTGRES_PASSWORD from the .env file)
//   secret-key         Secret text (SECRET_KEY from the .env file)

def SERVICES = ['user-service', 'task-service', 'frontend']

pipeline {
    agent any

    triggers {
        githubPush() // runs when the GitHub webhook reports a push
    }

    parameters {
        string(name: 'CLEANUP_DELAY_MINUTES', defaultValue: '15',
               description: 'Minutes to wait before cleanup, to check the app, Prometheus and Grafana')
        booleanParam(name: 'RUN_CLEANUP', defaultValue: true,
                     description: 'Remove the app, monitoring and images at the end')
    }

    options {
        timestamps()
        disableConcurrentBuilds()
        buildDiscarder(logRotator(numToKeepStr: '10'))
        timeout(time: 2, unit: 'HOURS')
    }

    environment {
        DOCKERHUB_USER = 'zojaja'
        TAG = "2.${env.BUILD_NUMBER}" // image version, e.g. zojaja/taskmanager-frontend:2.14
        PIP_NO_CACHE_DIR = '1'
        PIP_DISABLE_PIP_VERSION_CHECK = '1'
        PYTHONDONTWRITEBYTECODE = '1'
    }

    stages {
        stage('1. Code Fetch') {
            steps {
                checkout scm
                sh '''
                    echo "Repository: $(git config --get remote.origin.url)"
                    echo "Branch:     ${GIT_BRANCH}"
                    echo "Commit:     $(git log -1 --format='%h %s (%an, %ad)' --date=short)"
                    echo "Checkout status:"
                    git status --short --branch
                '''
            }
        }

        stage('2. Code Build') {
            // Each service's dependencies are installed inside a Python container.
            agent {
                docker {
                    image 'python:3.12-slim'
                    reuseNode true
                }
            }
            steps {
                script {
                    for (svc in SERVICES) {
                        sh """
                            echo "=== Building ${svc}"
                            export HOME=/tmp
                            python -m venv .venv/${svc}
                            .venv/${svc}/bin/pip install --quiet -r services/${svc}/requirements.txt
                            .venv/${svc}/bin/python -m compileall -q services/${svc}
                        """
                    }
                }
            }
        }

        stage('3. Unit Tests') {
            agent {
                docker {
                    image 'python:3.12-slim'
                    reuseNode true
                }
            }
            steps {
                sh 'rm -rf reports/unit && mkdir -p reports/unit'
                script {
                    for (svc in SERVICES) {
                        sh """
                            echo "=== Unit tests: ${svc}"
                            export HOME=/tmp
                            .venv/${svc}/bin/pip install --quiet -r services/${svc}/requirements-test.txt
                            cd services/${svc}
                            ../../.venv/${svc}/bin/python -m pytest -v -p no:cacheprovider \
                                --junitxml=../../reports/unit/${svc}.xml
                        """
                    }
                }
            }
            post {
                always {
                    junit testResults: 'reports/unit/*.xml', allowEmptyResults: true
                }
            }
        }

        stage('4. Docker Images') {
            steps {
                script {
                    docker.withRegistry('https://index.docker.io/v1/', 'dockerhub') {
                        for (svc in SERVICES) {
                            def image = docker.build("${DOCKERHUB_USER}/taskmanager-${svc}:${TAG}", "services/${svc}")
                            image.push()         // version tag, used by Kubernetes
                            image.push('latest') // newest build
                        }
                    }
                }
                echo "Pushed ${DOCKERHUB_USER}/taskmanager-{user-service,task-service,frontend}:${TAG}"
            }
        }

        stage('5. Functional Tests') {
            // Starts a temporary copy of the app with Docker Compose and runs the
            // Selenium tests against it. Screenshots are saved for failed tests.
            steps {
                withCredentials([
                    string(credentialsId: 'postgres-password', variable: 'POSTGRES_PASSWORD'),
                    string(credentialsId: 'secret-key', variable: 'SECRET_KEY')
                ]) {
                    sh '''
                        umask 077
                        printf 'POSTGRES_PASSWORD=%s\\nSECRET_KEY=%s\\n' "$POSTGRES_PASSWORD" "$SECRET_KEY" > .env
                    '''
                }
                sh 'bash scripts/run-functional-tests.sh'
            }
            post {
                always {
                    junit testResults: 'reports/functional/results.xml', allowEmptyResults: true
                    publishHTML(target: [
                        reportName: 'Functional Test Report',
                        reportDir: 'reports/functional',
                        reportFiles: 'report.html',
                        keepAll: true,
                        alwaysLinkToLastBuild: true,
                        allowMissing: true
                    ])
                    archiveArtifacts artifacts: 'reports/functional/**', allowEmptyArchive: true
                }
            }
        }

        stage('6. Kubernetes Deploy') {
            steps {
                sh '''
                    # The images just pushed, version $TAG, replace the ones in k8s/*.yaml.
                    bash scripts/deploy.sh "$TAG"

                    echo "=== Deployments, Services, autoscaler and storage"
                    kubectl -n taskmanager get deployments,services,hpa,pvc
                    kubectl get pv postgres-pv

                    echo "=== Images in use"
                    kubectl -n taskmanager get deployments \
                        -o custom-columns=NAME:.metadata.name,IMAGE:.spec.template.spec.containers[0].image

                    echo "=== Is the app reachable?"
                    curl -fsS --retry 10 --retry-delay 3 --retry-all-errors http://localhost:30080/ready
                    echo
                '''
            }
        }

        stage('7. Monitoring') {
            steps {
                sh '''
                    bash scripts/deploy-monitoring.sh
                    curl -fsS --retry 10 --retry-delay 3 --retry-all-errors http://localhost:30090/-/ready
                    echo
                    curl -fsS --retry 10 --retry-delay 3 --retry-all-errors http://localhost:30300/api/health
                    echo
                '''
            }
        }

        stage('8. Cleanup') {
            when {
                expression { params.RUN_CLEANUP != false } // also true on the first build
            }
            steps {
                echo "App: :30080, Prometheus: :30090, Grafana: :30300. Cleanup starts after the delay (default 15 minutes)."
                sleep time: ((params.CLEANUP_DELAY_MINUTES ?: '15').trim().isInteger() ? params.CLEANUP_DELAY_MINUTES.trim().toInteger() : 15), unit: 'MINUTES'
                sh 'bash scripts/cleanup.sh "$TAG"'
            }
        }
    }

    post {
        always {
            sh 'rm -f .env' // the passwords file is never left in the workspace
        }
        success {
            echo "Pipeline finished. Version ${TAG} was built, tested and deployed."
        }
        failure {
            echo 'Pipeline failed. The stages after the failed one were skipped; see the log above.'
        }
    }
}
