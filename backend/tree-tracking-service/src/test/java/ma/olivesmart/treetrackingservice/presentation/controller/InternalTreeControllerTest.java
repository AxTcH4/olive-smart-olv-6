package ma.olivesmart.treetrackingservice.presentation.controller;

import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.List;
import ma.olivesmart.treetrackingservice.application.service.TreeMatchingService;
import ma.olivesmart.treetrackingservice.application.service.TreeQueryService;
import ma.olivesmart.treetrackingservice.domain.exception.TreeNotFoundException;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(InternalTreeController.class)
class InternalTreeControllerTest {

    private static final String TREE_ID = "6f1c1c1e-0d57-4f5e-9f7e-2f3d0b0a1a11";

    @Autowired MockMvc mvc;
    @MockitoBean TreeMatchingService service;
    @MockitoBean TreeQueryService queries;

    @Test
    void existingTreeGives200WithoutBody() throws Exception {
        when(service.history(TREE_ID)).thenReturn(List.of());

        mvc.perform(get("/internal/trees/{id}/history", TREE_ID))
                .andExpect(status().isOk())
                .andExpect(content().string(""));

        verify(service).history(TREE_ID);
    }

    @Test
    void unknownTreeGives404WithExistingErrorCode() throws Exception {
        doThrow(new TreeNotFoundException()).when(service).history("unknown");

        mvc.perform(get("/internal/trees/{id}/history", "unknown"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.success").value(false))
                .andExpect(jsonPath("$.error.code").value("TREE_NOT_FOUND"));
    }
}
