// Cree au demarrage le job multibranche "olivesmart" : depot GitHub de l'equipe, branches main et integration,
// script jenkins/ci.groovy, scan toutes les 5 minutes (un push declenche donc un build sans webhook).
import jenkins.model.Jenkins
import jenkins.branch.BranchSource
import jenkins.plugins.git.GitSCMSource
import jenkins.plugins.git.traits.BranchDiscoveryTrait
import jenkins.scm.impl.trait.WildcardSCMHeadFilterTrait
import com.cloudbees.hudson.plugins.folder.computed.PeriodicFolderTrigger
import org.jenkinsci.plugins.workflow.multibranch.WorkflowMultiBranchProject

def repo = System.getenv('OLIVESMART_REPO') ?: 'https://github.com/AxTcH4/olive-smart-olv-6.git'
def j = Jenkins.get()
j.setNumExecutors((System.getenv('JENKINS_EXECUTORS') ?: '3') as int)
if (j.getItem('olivesmart') == null) {
  def mb = j.createProject(WorkflowMultiBranchProject, 'olivesmart')
  def src = new GitSCMSource(repo)
  src.setTraits([new BranchDiscoveryTrait(), new WildcardSCMHeadFilterTrait('main integration', '')])
  mb.getSourcesList().add(new BranchSource(src))
  mb.getProjectFactory().setScriptPath('jenkins/ci.groovy')
  mb.addTrigger(new PeriodicFolderTrigger('5m'))
  mb.save()
  mb.scheduleBuild2(0)
}
j.save()
