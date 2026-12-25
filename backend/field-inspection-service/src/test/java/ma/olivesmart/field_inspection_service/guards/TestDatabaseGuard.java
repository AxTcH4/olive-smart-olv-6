package ma.olivesmart.field_inspection_service.guards;

import java.util.regex.Pattern;
import org.springframework.boot.EnvironmentPostProcessor;
import org.springframework.boot.SpringApplication;
import org.springframework.core.env.ConfigurableEnvironment;

/**
 * Test-classpath only. Aborts the test context if the resolved datasource URL is not the dedicated test
 * database, so tests (create-drop, deleteAll) can never run against field_inspection_db.
 */
public class TestDatabaseGuard implements EnvironmentPostProcessor {

    private static final Pattern OK = Pattern.compile("^jdbc:mysql://[^/]+/field_inspection_test_db(\\?.*)?$");

    @Override
    public void postProcessEnvironment(ConfigurableEnvironment env, SpringApplication application) {
        String url;
        try {
            url = env.getProperty("spring.datasource.url");
        } catch (IllegalArgumentException unresolvedPlaceholder) {
            return; // no URL available: nothing can connect
        }
        if (url != null && !url.isBlank() && !OK.matcher(url).matches()) {
            throw new IllegalStateException(
                    "Refusing to run tests: datasource must be field_inspection_test_db, got " + url.replaceAll("//.*@", "//***@"));
        }
    }
}
