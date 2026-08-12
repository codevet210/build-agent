import { ApolloClient, HttpLink, InMemoryCache } from "@apollo/client";

export const client = new ApolloClient({
  // Passing `uri` directly is deprecated in Apollo 3.14 and logs an error.
  link: new HttpLink({ uri: "/graphql" }),
  cache: new InMemoryCache(),
});
