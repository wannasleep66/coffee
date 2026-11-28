import { TextInput, type TextInputProps } from "@mantine/core";

export function SearchInput(props: TextInputProps) {
  return (
    <TextInput
      type="search"
      leftSectionPointerEvents="none"
      leftSection={
        <svg
          aria-hidden="true"
          width="17"
          height="17"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.7"
          strokeLinecap="round"
        >
          <circle cx="10.5" cy="10.5" r="6.5" />
          <path d="m16 16 5 5" />
        </svg>
      }
      {...props}
    />
  );
}
