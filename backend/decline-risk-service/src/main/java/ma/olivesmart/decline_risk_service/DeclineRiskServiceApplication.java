package ma.olivesmart.decline_risk_service;

import ma.olivesmart.decline_risk_service.config.RiskRuleProperties;
import ma.olivesmart.decline_risk_service.config.MessagingProperties;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.cloud.client.discovery.EnableDiscoveryClient;
import org.springframework.cloud.openfeign.EnableFeignClients;

@SpringBootApplication
@EnableDiscoveryClient
@EnableFeignClients
@EnableConfigurationProperties({RiskRuleProperties.class, MessagingProperties.class})
public class DeclineRiskServiceApplication {

    public static void main(String[] args) {
        SpringApplication.run(DeclineRiskServiceApplication.class, args);
    }

}
