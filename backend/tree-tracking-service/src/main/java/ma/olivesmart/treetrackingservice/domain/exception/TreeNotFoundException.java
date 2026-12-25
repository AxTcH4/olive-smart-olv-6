package ma.olivesmart.treetrackingservice.domain.exception;

public class TreeNotFoundException extends RuntimeException {
    public TreeNotFoundException() { super("Tree not found"); }
}