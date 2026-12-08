import { useEffect, useRef } from 'react';
import { Button, Tooltip } from '@fluentui/react-components';

interface ComposerProps {
  value: string;
  onChange: (v: string) => void;
  onSend: () => void;
  disabled: boolean;
  onOpenSources: () => void;
}

export function Composer(props: ComposerProps) {
  const ref = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (el) {
      el.style.height = 'auto';
      el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
    }
  }, [props.value]);

  const keyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      if (!props.disabled && props.value.trim()) {
        props.onSend();
      }
    }
  };

  return (
    <div className="composer-wrap">
      <div className="composer">
        <Tooltip content="Knowledge sources" relationship="label">
          <Button
            appearance="subtle"
            icon={<i className="bi bi-folder2-open" style={{ fontSize: 17 }} aria-hidden="true" />}
            aria-label="Knowledge sources"
            onClick={props.onOpenSources}
          />
        </Tooltip>
        <textarea
          ref={ref}
          rows={1}
          placeholder="Ask about your documents, SharePoint and Power BI..."
          value={props.value}
          onChange={(e) => props.onChange(e.target.value)}
          onKeyDown={keyDown}
          aria-label="Message"
        />
        {!props.value && !props.disabled && <span className="kbd">Enter ↵</span>}
        <Tooltip content="Send" relationship="label">
          <span>
            <Button
              appearance="primary"
              shape="circular"
              icon={<i className="bi bi-arrow-up" style={{ fontSize: 18 }} aria-hidden="true" />}
              aria-label="Send message"
              disabled={props.disabled || !props.value.trim()}
              onClick={props.onSend}
            />
          </span>
        </Tooltip>
      </div>
    </div>
  );
}
