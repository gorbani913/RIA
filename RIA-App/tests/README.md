# Cross-application tests

Backend health and PostgreSQL migration tests live in backend/tests. Tenant isolation, authentication and full UI end-to-end tests become release gates when those features are implemented. Database integration must use ria_app_test, never a client or development database.
